# ai_service/test/agentic/test_session_runs.py
"""Wave 3: the run owner on its own (AT-28, 30, 51, 57, 58, 59; write fence).

Real RunManager with short limits and small stand-in runs. The same rules on the
real application are in test_disconnect_integrity.
"""
import asyncio
import logging
import time

import pytest

from ai_service.src.agentic import session_runs
from ai_service.src.agentic.session_registry import SessionHandle
from ai_service.src.agentic.session_runs import (
    MAX_BUFFERED_EVENTS,
    RunManager,
    RunState,
    SessionBusy,
    StaleWrite,
    fence_checkpointer,
)

pytestmark = pytest.mark.real_auth

A = SessionHandle(session_id="s-a", thread_id="t-a", reference="ref-a")
B = SessionHandle(session_id="s-b", thread_id="t-b", reference="ref-b")


def stopped(run):
    return [f"stopped:{run.state.value}"]


def config(handle=A):
    return {"configurable": {"thread_id": handle.thread_id}}


class Saver:
    def __init__(self, delay=0.0):
        self.written = []
        self.delay = delay
        self.open = 0

    async def aput(self, config, value, *rest):
        self.open += 1
        await asyncio.sleep(self.delay)
        self.written.append((config["configurable"]["thread_id"], value))
        self.open -= 1

    async def aput_writes(self, config, writes, task_id, task_path=""):
        self.written.append((config["configurable"]["thread_id"], writes))


async def until(condition, timeout=3.0):
    end = asyncio.get_running_loop().time() + timeout
    while not condition():
        assert asyncio.get_running_loop().time() < end, "condition not reached"
        await asyncio.sleep(0.005)


async def read_all(run):
    return [chunk async for chunk in run.read()]


@pytest.fixture
def leave():
    """Set when the test ends, so a run that ignores cancellation cannot outlive a failing test."""
    event = Leave()
    yield event
    event.set()


class Leave:
    """Like asyncio.Event for one purpose, but usable from fixture teardown outside the loop."""

    def __init__(self):
        self._set = False
        self._deadline = time.monotonic() + 10

    def set(self):
        self._set = True

    def is_set(self):
        # The deadline keeps a failing test from waiting for a run nobody stops any more.
        return self._set or time.monotonic() > self._deadline

    async def wait(self):
        while not self.is_set():
            await asyncio.sleep(0.005)


def simple(result=("end",), gate=None, before=()):
    async def produce(run):
        for chunk in before:
            run.emit(chunk)
        if gate is not None:
            await gate.wait()
        return list(result)
    return produce


def test_the_limit_is_fifteen_minutes_for_one_run():
    assert session_runs.RUN_LIMIT_SECONDS == 900
    manager = RunManager()
    assert manager._limit == 900 and manager._confirmation > 0


@pytest.mark.asyncio
async def test_a_session_runs_once_at_a_time_and_others_are_independent():
    manager, gate = RunManager(), asyncio.Event()
    run = manager.start(A, simple(gate=gate), stopped)
    with pytest.raises(SessionBusy) as busy:
        manager.start(A, simple(), stopped)
    assert busy.value.recovery_required is False
    other = manager.start(B, simple(["b"]), stopped)
    assert await read_all(other) == ["b"]
    assert manager.holds("t-a") and not manager.holds("t-b")
    gate.set()
    assert await read_all(run) == ["end"]
    assert not manager.holds("t-a")
    assert await read_all(manager.start(A, simple(["again"]), stopped)) == ["again"]


@pytest.mark.asyncio
async def test_the_session_is_free_before_the_client_sees_the_end():
    manager = RunManager()
    for _ in range(20):
        run = manager.start(A, simple(before=["progress"]), stopped)
        async for chunk in run.read():
            if chunk == "end":
                assert not manager.holds("t-a")


@pytest.mark.asyncio
async def test_a_failing_run_releases_after_it_stopped_and_logs_no_text(caplog):
    caplog.set_level(logging.DEBUG)
    manager = RunManager()

    async def produce(run):
        raise ValueError("patient has diabetes")
    run = manager.start(A, produce, stopped)
    assert await read_all(run) == ["stopped:ended"]
    assert not manager.holds("t-a")
    assert "ValueError" in caplog.text and "diabetes" not in caplog.text and "t-a" not in caplog.text


# --- disconnect -------------------------------------------------------------------

@pytest.mark.asyncio
@pytest.mark.parametrize("reader", ["never started", "cancelled while waiting", "closed after the first event"])
async def test_a_reader_that_goes_away_changes_nothing(reader):
    manager, gate, finished = RunManager(), asyncio.Event(), []

    async def produce(run):
        run.emit("first")
        await gate.wait()
        run.emit("second")
        finished.append(True)
        return ["end"]
    run = manager.start(A, produce, stopped)
    if reader == "cancelled while waiting":
        task = asyncio.create_task(read_all(run))
        await asyncio.sleep(0.02)
        task.cancel()
        await asyncio.wait({task})
    elif reader == "closed after the first event":
        generator = run.read()
        assert await generator.__anext__() == "first"
        await generator.aclose()
    await asyncio.sleep(0.05)
    assert manager.holds("t-a") and run.cancel_requests == 0 and not run.task.done()
    with pytest.raises(SessionBusy):
        manager.start(A, simple(), stopped)
    gate.set()
    await until(lambda: not manager.holds("t-a"))
    assert finished == [True] and run.state is RunState.ENDED


@pytest.mark.asyncio
async def test_output_nobody_reads_stays_bounded_and_the_end_is_kept():
    manager = RunManager()

    async def produce(run):
        for i in range(MAX_BUFFERED_EVENTS * 2):
            run.emit(str(i))
        return ["end"]
    run = manager.start(A, produce, stopped)
    await until(lambda: not manager.holds("t-a"))
    chunks = await read_all(run)
    assert len(chunks) == MAX_BUFFERED_EVENTS + 1 and chunks[-1] == "end"


# --- AT-57, AT-58, AT-59 ------------------------------------------------------------

@pytest.mark.asyncio
async def test_at57_a_run_over_the_limit_is_asked_once_and_released_after_it_ended(caplog):
    manager = RunManager(limit=0.1, confirmation=2)
    cancels, cleaned, saver = [], [], Saver()
    fence_checkpointer(saver)

    async def produce(run):
        try:
            await asyncio.sleep(60)
        except asyncio.CancelledError:
            cancels.append(True)
            assert manager.holds("t-a")
            await asyncio.sleep(0.3)                     # cleanup that takes a while
            await saver.aput(config(), "last")
            cleaned.append(True)
            raise
    run = manager.start(A, produce, stopped)
    await until(lambda: cancels)
    for _ in range(5):
        assert manager.holds("t-a") and not cleaned and run.state is RunState.STOPPING
        with pytest.raises(SessionBusy):
            manager.start(A, simple(), stopped)
        await asyncio.sleep(0.02)
    assert await read_all(run) == ["stopped:ended"]
    assert cleaned == [True] and cancels == [True] and run.cancel_requests == 1
    assert run.task.done() and not manager.holds("t-a")
    written = list(saver.written)
    await asyncio.sleep(0.3)
    assert saver.written == written == [("t-a", "last")]
    assert await read_all(manager.start(A, simple(), stopped)) == ["end"]


@pytest.mark.asyncio
async def test_at58_a_run_that_ignores_the_request_keeps_the_session_for_good(caplog, leave):
    manager = RunManager(limit=0.05, confirmation=0.2)
    cancels = []

    async def produce(run):
        while not leave.is_set():
            try:
                await leave.wait()
            except asyncio.CancelledError:
                cancels.append(True)
        return ["too late"]
    run = manager.start(A, produce, stopped)
    assert await read_all(run) == ["stopped:recovery_required"]
    assert run.state is RunState.RECOVERY_REQUIRED and manager.recovery_required("t-a")
    for _ in range(3):
        with pytest.raises(SessionBusy) as busy:
            manager.start(A, simple(), stopped)
        assert busy.value.recovery_required is True
    assert cancels == [True] and run.cancel_requests == 1
    run.request_stop()                                    # asking again does nothing
    await asyncio.sleep(0.02)
    assert cancels == [True]
    assert "not confirmed" in caplog.text and "t-a" not in caplog.text and "s-a" not in caplog.text
    assert await read_all(manager.start(B, simple(["b"]), stopped)) == ["b"]      # only this session

    leave.set()                                           # even if it ends later, nobody confirmed it
    await until(run.task.done)
    await asyncio.sleep(0.1)
    with pytest.raises(SessionBusy):
        manager.start(A, simple(), stopped)


@pytest.mark.asyncio
async def test_at58_writes_that_never_settle_keep_the_session(leave):
    manager = RunManager(limit=5, confirmation=0.3)
    saver = Saver()
    fence_checkpointer(saver)

    async def keep_writing():
        while not leave.is_set():
            await saver.aput(config(), "again")
            await asyncio.sleep(0.005)

    async def produce(run):
        produce.child = asyncio.create_task(keep_writing())
        return ["end"]
    run = manager.start(A, produce, stopped)
    await until(lambda: run.state is RunState.RECOVERY_REQUIRED)
    assert run.task.done() and manager.recovery_required("t-a")
    leave.set()
    await produce.child


@pytest.mark.asyncio
async def test_at59_the_limit_counts_each_run_alone():
    manager = RunManager(limit=0.4, confirmation=1)

    async def produce(run):
        await asyncio.sleep(0.25)
        return ["end"]
    for _ in range(3):                                    # 0.75 s together, 0.25 s each
        run = manager.start(A, produce, stopped)
        assert await read_all(run) == ["end"]
        assert run.cancel_requests == 0 and not run.timed_out
    both = [manager.start(h, produce, stopped) for h in (A, B)]
    for run in both:
        assert await read_all(run) == ["end"] and run.cancel_requests == 0


# --- checkpoint writes ------------------------------------------------------------------

@pytest.mark.asyncio
async def test_the_session_waits_for_a_write_that_outlives_the_task():
    manager, saver = RunManager(limit=5, confirmation=2), Saver(delay=0.3)
    fence_checkpointer(saver)

    async def produce(run):
        produce.child = asyncio.create_task(saver.aput(config(), "late"))
        await asyncio.sleep(0)
        return ["end"]
    run = manager.start(A, produce, stopped)
    await until(run.task.done)
    while saver.open:
        assert manager.holds("t-a")
        await asyncio.sleep(0.01)
    await until(lambda: not manager.holds("t-a"))
    assert saver.written == [("t-a", "late")]


@pytest.mark.asyncio
async def test_a_write_that_starts_after_the_release_is_refused():
    manager, saver = RunManager(), Saver()
    fence_checkpointer(saver)
    go = asyncio.Event()

    async def late():
        await go.wait()
        await saver.aput(config(), "stale")

    async def produce(run):
        produce.child = asyncio.create_task(late())
        return ["end"]
    old = manager.start(A, produce, stopped)
    assert await read_all(old) == ["end"]

    gate = asyncio.Event()

    async def newer(run):
        await saver.aput(config(), "new")
        await gate.wait()
        return ["end"]
    run = manager.start(A, newer, stopped)
    await until(lambda: saver.written)
    go.set()
    with pytest.raises(StaleWrite):
        await produce.child
    assert saver.written == [("t-a", "new")]              # the older run wrote nothing into the newer one
    gate.set()
    assert await read_all(run) == ["end"]


@pytest.mark.asyncio
async def test_a_run_can_write_only_its_own_thread():
    manager, saver, seen = RunManager(), Saver(), []
    fence_checkpointer(saver)

    async def produce(run):
        for call in (saver.aput(config(B), "x"), saver.aput_writes(config(B), [("a", 1)], "task")):
            try:
                await call
            except StaleWrite:
                seen.append(True)
        await saver.aput_writes(config(A), [("a", 1)], "task", task_path="p")
        return ["end"]
    await read_all(manager.start(A, produce, stopped))
    assert seen == [True, True] and [t for t, _ in saver.written] == ["t-a"]


@pytest.mark.asyncio
async def test_writes_outside_a_run_and_the_signature_are_unchanged():
    import inspect
    saver = Saver()
    before = inspect.signature(saver.aput_writes)
    fence_checkpointer(saver)
    assert inspect.signature(saver.aput_writes) == before and "task_path" in before.parameters
    await saver.aput(config(), "maintenance")
    assert saver.written == [("t-a", "maintenance")]


# --- shutdown and supervisor --------------------------------------------------------------

@pytest.mark.asyncio
async def test_shutdown_asks_once_waits_and_starts_nothing_new():
    manager, cancels = RunManager(limit=60, confirmation=1), []

    async def produce(run):
        try:
            await asyncio.sleep(60)
        except asyncio.CancelledError:
            cancels.append(True)
            await asyncio.sleep(0.1)
            raise
    run = manager.start(A, produce, stopped)
    await asyncio.sleep(0.01)
    await manager.shutdown()
    assert cancels == [True] and run.task.done() and not manager.holds("t-a")
    with pytest.raises(SessionBusy):
        manager.start(B, simple(), stopped)


@pytest.mark.asyncio
async def test_a_lost_supervisor_keeps_the_session():
    manager, gate = RunManager(), asyncio.Event()
    run = manager.start(A, simple(gate=gate), stopped)
    await asyncio.sleep(0)
    (supervisor,) = manager._supervisors
    supervisor.cancel()
    await asyncio.wait({supervisor})
    assert run.state is RunState.RECOVERY_REQUIRED and manager.holds("t-a")
    gate.set()
    await until(run.task.done)
    assert manager.holds("t-a")


@pytest.mark.asyncio
async def test_representations_reveal_no_id():
    manager = RunManager()
    run = manager.start(A, simple(), stopped)
    assert "t-a" not in repr(run) and "s-a" not in repr(run)
    await read_all(run)
