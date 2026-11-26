# ai_service/src/agentic/session_runs.py
"""One graph run at a time per session, owned by the server.

The run holds the session from before the response starts until the run itself
has ended and its checkpoint writes are done. The response only reads the run's
output: a client that goes away changes nothing, the run continues to its next
pause (AUTH-OD-30) and the session stays busy until then.

A run that exceeds its time limit is asked once to stop. If its end cannot be
confirmed the session is never released: further requests stay refused until the
service restarts.

One process, one event loop. Nothing here protects a session against another
worker or against direct access to a checkpoint database.
"""
from __future__ import annotations

import asyncio
import contextvars
import functools
import logging
import time
from collections import deque
from enum import Enum
from typing import Any, AsyncIterator, Awaitable, Callable, Deque, Dict, List, Optional, Set

from .session_registry import SessionHandle

logger = logging.getLogger(__name__)

# MG-8: per run, not per session.
RUN_LIMIT_SECONDS = 15 * 60
# How long to wait for a run to end after it was asked to stop.
STOP_CONFIRMATION_SECONDS = 30
# Writes must stay unchanged this long before the session is released.
SETTLE_SECONDS = 0.02
# Progress events kept for a reader that is slow; the closing events are always kept.
MAX_BUFFERED_EVENTS = 2000

_current_run: contextvars.ContextVar[Optional["Run"]] = contextvars.ContextVar("gocare_current_run", default=None)


class SessionBusy(Exception):
    """Another run holds the session, or a run whose end was never confirmed."""

    def __init__(self, recovery_required: bool = False) -> None:
        super().__init__("session busy")
        self.recovery_required = recovery_required


class StaleWrite(RuntimeError):
    """A run tried to write a checkpoint it no longer, or never, owned."""


class RunState(str, Enum):
    RUNNING = "running"
    STOPPING = "stopping"
    ENDED = "ended"
    RECOVERY_REQUIRED = "recovery_required"


class Run:
    def __init__(self, handle: SessionHandle) -> None:
        self.reference = handle.reference
        self.thread_id = handle.thread_id
        self.state = RunState.RUNNING
        self.task: Optional[asyncio.Task] = None
        self.cancel_requests = 0
        self.timed_out = False
        self.writes_in_flight = 0
        self.writes = 0
        self._events: Deque[str] = deque()
        self._wake = asyncio.Event()
        self._output_closed = False
        self._reader_gone = False

    def __repr__(self) -> str:
        return f"Run(ref={self.reference}, state={self.state.value})"

    # -- output: never blocks and never ends the run ----------------------------
    def emit(self, chunk: str) -> None:
        """A progress event. Dropped when nobody reads or the reader is far behind."""
        if not self._reader_gone and len(self._events) < MAX_BUFFERED_EVENTS:
            self._events.append(chunk)
            self._wake.set()

    def _finish_output(self, chunks: List[str]) -> None:
        if not self._reader_gone:
            self._events.extend(chunks)
        self._output_closed = True
        self._wake.set()

    async def read(self) -> AsyncIterator[str]:
        try:
            while True:
                while self._events:
                    yield self._events.popleft()
                if self._output_closed:
                    return
                self._wake.clear()
                await self._wake.wait()
        finally:
            self._reader_gone = True
            self._events.clear()

    # -- stopping ----------------------------------------------------------------
    def request_stop(self) -> None:
        """Ask the run to stop. Only the first request does anything."""
        if self.cancel_requests or self.task is None or self.task.done():
            return
        self.cancel_requests += 1
        self.state = RunState.STOPPING
        self.task.cancel()

    # -- checkpoint writes ---------------------------------------------------------
    def check_write(self, config: Any) -> None:
        thread_id = (config or {}).get("configurable", {}).get("thread_id")
        if self.state is RunState.ENDED or thread_id != self.thread_id:
            logger.error("Checkpoint write refused (session ref %s, run %s)", self.reference, self.state.value)
            raise StaleWrite("checkpoint write refused")


# Runs until its next pause and returns the closing events.
Producer = Callable[[Run], Awaitable[List[str]]]
# Closing events for a run that was stopped or failed unexpectedly.
Closing = Callable[[Run], List[str]]


class RunManager:
    def __init__(self, limit: float = RUN_LIMIT_SECONDS, confirmation: float = STOP_CONFIRMATION_SECONDS) -> None:
        self._limit = limit
        self._confirmation = confirmation
        self._held: Dict[str, Run] = {}
        self._supervisors: Set[asyncio.Task] = set()
        self._closing = False

    def start(self, handle: SessionHandle, produce: Producer, stopped: Closing) -> Run:
        """Take the session and start the run, or raise SessionBusy. Never waits.

        There is no await between taking the session and starting its supervisor,
        so a session cannot be taken without somebody responsible for releasing it.
        """
        holder = self._held.get(handle.thread_id)
        if holder is not None:
            raise SessionBusy(holder.state is RunState.RECOVERY_REQUIRED)
        if self._closing:
            raise SessionBusy()
        run = Run(handle)
        context = contextvars.copy_context()
        context.run(_current_run.set, run)
        loop = asyncio.get_running_loop()
        self._held[handle.thread_id] = run
        try:
            run.task = loop.create_task(produce(run), context=context)
            supervisor = loop.create_task(self._supervise(run, stopped))
        except BaseException:
            if run.task is None:
                del self._held[handle.thread_id]
            else:
                run.state = RunState.RECOVERY_REQUIRED
                run.task.cancel()
            raise
        self._supervisors.add(supervisor)
        supervisor.add_done_callback(self._supervisors.discard)
        return run

    def holds(self, thread_id: str) -> bool:
        return thread_id in self._held

    def recovery_required(self, thread_id: str) -> bool:
        run = self._held.get(thread_id)
        return run is not None and run.state is RunState.RECOVERY_REQUIRED

    async def shutdown(self) -> None:
        """Ask every run to stop and wait for the supervisors, within the confirmation time."""
        self._closing = True
        for run in list(self._held.values()):
            run.request_stop()
        if self._supervisors:
            await asyncio.wait(set(self._supervisors), timeout=2 * self._confirmation + 1)

    async def _supervise(self, run: Run, stopped: Closing) -> None:
        confirmed = False
        try:
            await asyncio.wait({run.task}, timeout=self._limit)
            if not run.task.done():
                run.timed_out = True
                logger.warning("Run time limit reached (session ref %s)", run.reference)
                run.request_stop()
                await asyncio.wait({run.task}, timeout=self._confirmation)
            confirmed = run.task.done() and await self._writes_settled(run)
        finally:
            # Reached on every path, including a cancelled supervisor: without
            # confirmation the session is kept, never released.
            if confirmed:
                run.state = RunState.ENDED
                del self._held[run.thread_id]
            else:
                run.state = RunState.RECOVERY_REQUIRED
                logger.error("Run end not confirmed, session kept (session ref %s)", run.reference)
            # After the release, so a client that has seen the end is not told "busy".
            run._finish_output(self._closing_events(run, stopped))

    async def _writes_settled(self, run: Run) -> bool:
        """True once no checkpoint write of this run is open or newly appearing."""
        deadline = time.monotonic() + self._confirmation
        while True:
            seen = run.writes
            for _ in range(3):
                await asyncio.sleep(0)
            await asyncio.sleep(SETTLE_SECONDS)
            if run.writes_in_flight == 0 and run.writes == seen:
                return True
            if time.monotonic() > deadline:
                return False

    @staticmethod
    def _closing_events(run: Run, stopped: Closing) -> List[str]:
        if run.task is not None and run.task.done() and not run.task.cancelled():
            error = run.task.exception()
            if error is None:
                return run.task.result()
            logger.error("Run failed (session ref %s): %s", run.reference, type(error).__name__)
        return stopped(run)


def fence_checkpointer(saver: Any) -> None:
    """Refuse checkpoint writes of a run that has ended, or for another thread.

    The run travels in a context variable, which LangGraph copies into the tasks
    that write. A write outside any run (tests, maintenance) is not affected.
    """
    for name in ("aput", "aput_writes"):
        setattr(saver, name, _fenced(getattr(saver, name)))


def _fenced(write: Callable[..., Awaitable[Any]]) -> Callable[..., Awaitable[Any]]:
    @functools.wraps(write)
    async def fenced(config: Any, *args: Any, **kwargs: Any) -> Any:
        run = _current_run.get()
        if run is None:
            return await write(config, *args, **kwargs)
        run.check_write(config)
        run.writes_in_flight += 1
        try:
            return await write(config, *args, **kwargs)
        finally:
            run.writes_in_flight -= 1
            run.writes += 1
    return fenced
