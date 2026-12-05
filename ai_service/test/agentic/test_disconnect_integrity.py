# ai_service/test/agentic/test_disconnect_integrity.py
"""Wave 3: lock, disconnect and stopping on the real application (AT-28 to 30, 51 to 53, 57, 58).

The ASGI application is driven directly, so a disconnect is exactly what the
server would report and no socket is involved. Real verifier, registry, graph
and saver; scripted agents, one of which can be held open.

Absence of late writes is sampled (several loop cycles, then 2 s). It shows what
was observed, not every possible interleaving. One process only.
"""
import asyncio
import json
import uuid

import pytest

from ai_service import main
from ai_service.src.agentic.demo import scenario, scripted_agents
from ai_service.src.agentic.session_runs import RunManager, RunState, fence_checkpointer
from auth_support import CertificateEndpoint, bearer, token
from test_e5a_workflow import demo_env, no_network, real_model_paths  # noqa: F401  (fixtures)

pytestmark = pytest.mark.real_auth


class Call:
    """One request, with control over the client's side of the connection."""

    def __init__(self, path, body, uid="uid-A"):
        raw = json.dumps(body).encode()
        headers = [(b"content-type", b"application/json"), (b"host", b"test"),
                   *[(k.lower().encode(), v.encode()) for k, v in bearer(token(uid)).items()]]
        # Version 2.3, as uvicorn reports it: Starlette then listens for the disconnect itself.
        self.scope = {"type": "http", "asgi": {"version": "3.0", "spec_version": "2.3"}, "http_version": "1.1",
                      "method": "POST", "path": path, "raw_path": path.encode(), "query_string": b"", "root_path": "",
                      "scheme": "http", "headers": headers, "server": ("test", 80), "client": ("test", 1),
                      "app": main.app, "state": {}}
        self._body, self._sent_body = raw, False
        self.gone = asyncio.Event()
        self.sending = asyncio.Event()
        self.sending.set()
        self.blocked_in_send = asyncio.Event()
        self.status, self.chunks = None, []

    async def receive(self):
        if not self._sent_body:
            self._sent_body = True
            return {"type": "http.request", "body": self._body, "more_body": False}
        await self.gone.wait()
        return {"type": "http.disconnect"}

    async def send(self, message):
        if message["type"] == "http.response.start":
            self.status = message["status"]
            return
        if not self.sending.is_set():
            self.blocked_in_send.set()
            await self.sending.wait()
        self.chunks.append(message.get("body", b""))

    async def run(self):
        await main.app(self.scope, self.receive, self.send)
        return self

    @property
    def text(self):
        return b"".join(self.chunks).decode()

    @property
    def closing(self):
        lines = [line[6:] for line in self.text.split("\n") if line.startswith("data: ")]
        assert lines[-1] == "[DONE]", self.text
        return json.loads(lines[-2])


class Gate:
    """Holds one kind of scripted agent open until released."""

    def __init__(self, monkeypatch):
        self.label, self.entered, self.release = None, asyncio.Event(), asyncio.Event()
        self.ignore_cancel = False
        self.cancelled = 0
        real = scripted_agents.ScriptedAgent.ainvoke
        gate = self

        async def ainvoke(agent, *args, **kwargs):
            if agent.label == gate.label:
                gate.entered.set()
                while not gate.release.is_set():
                    try:
                        await gate.release.wait()
                    except asyncio.CancelledError:
                        gate.cancelled += 1
                        if not gate.ignore_cancel:
                            raise
            return await real(agent, *args, **kwargs)
        monkeypatch.setattr(scripted_agents.ScriptedAgent, "ainvoke", ainvoke)

    def hold(self, label):
        self.label = label
        self.entered.clear()
        self.release.clear()


class Service:
    def __init__(self, gate):
        self.gate = gate
        self.server = main.app.state.graph_server
        self.saver = self.server.checkpointer
        self.calls = []
        for target, names in ((self.server.graph, ("aget_state", "aupdate_state", "astream", "astream_events")),
                              (self.saver, ("aget_tuple", "aput", "aput_writes"))):
            for name in names:
                self._spy(target, name)

    def _spy(self, target, name):
        real = getattr(target, name)

        def spy(*args, **kwargs):
            self.calls.append(name)
            return real(*args, **kwargs)
        setattr(target, name, spy)

    @property
    def runs(self):
        return main.app.state.runs

    async def create(self, uid="uid-A"):
        call = await Call("/sessions", {}, uid).run()
        assert call.status == 201
        return json.loads(call.text)["session_id"]

    def call(self, session, text, uid="uid-A"):
        return Call("/chat/stream", {"session_id": session, "user_input": text,
                                     "session_state": {"user_profile": scenario.DEMO_PROFILE}}, uid)

    async def say(self, session, text, uid="uid-A"):
        return await self.call(session, text, uid).run()

    async def choose(self, session, selected, uid="uid-A"):
        return await self.say(session, json.dumps({"type": "select", "selected_id": selected}), uid)

    async def to(self, session, stage):
        call = await self.say(session, scenario.DEMO_REQUEST)
        for name, pick in (("medical", None), ("travel", "demo-med-1"), ("logistics", "demo-htl-1")):
            if pick:
                call = await self.choose(session, pick)
            if name == stage:
                return call.closing

    def thread(self, session, uid="uid-A"):
        return main.app.state.session_registry._records[(uid, session)].thread_id

    def config(self, session):
        return {"configurable": {"thread_id": self.thread(session)}}

    def fingerprint(self, session):
        thread = self.thread(session)
        return ({ns: sorted(ids) for ns, ids in self.saver.storage.get(thread, {}).items() if ids},
                # Reads allocate empty entries (AF-10); they hold nothing.
                sorted((str(k), sorted(map(str, v))) for k, v in self.saver.writes.items() if k[0] == thread and v),
                sum(1 for k in self.saver.blobs if k[0] == thread))

    async def competing_requests_are_refused(self, session):
        before, fingerprint = len(self.calls), self.fingerprint(session)
        for text in ("hello", json.dumps({"type": "select", "selected_id": "demo-med-1"}),
                     json.dumps({"type": "redo", "target_node": "medical_dept"})):
            other = await self.say(session, text)
            assert other.status == 409 and json.loads(other.text) == {"detail": main.BUSY_MESSAGE}
            assert "data:" not in other.text
        assert len(self.calls) == before                       # no checkpoint was read or written for them
        assert self.fingerprint(session) == fingerprint

    async def stays_held(self, session):
        for _ in range(10):
            assert self.runs.holds(self.thread(session))
            await asyncio.sleep(0)
        await asyncio.sleep(0.3)
        assert self.runs.holds(self.thread(session))

    async def released(self, session, timeout=10):
        end = asyncio.get_running_loop().time() + timeout
        while self.runs.holds(self.thread(session)):
            assert asyncio.get_running_loop().time() < end, "not released"
            await asyncio.sleep(0.005)

    async def nothing_is_written_any_more(self, session):
        after = self.fingerprint(session)
        for _ in range(20):
            await asyncio.sleep(0)
        assert self.fingerprint(session) == after
        await asyncio.sleep(2)
        assert self.fingerprint(session) == after


@pytest.fixture
def scenario_run(demo_env, no_network, real_model_paths, monkeypatch):
    CertificateEndpoint().install(monkeypatch)

    def run(test, **limits):
        async def body():
            gate = Gate(monkeypatch)
            async with main.lifespan(main.app):
                if limits:
                    main.app.state.runs = RunManager(**limits)
                try:
                    await asyncio.wait_for(test(Service(gate)), 60)
                finally:
                    # Whatever failed, nothing may stay open: the shutdown waits for runs.
                    gate.ignore_cancel = False
                    gate.release.set()
                    await asyncio.sleep(0.05)
        asyncio.run(body())
        assert no_network == [] and real_model_paths == []
    return run


# --- AT-28, AT-29, AT-30 ------------------------------------------------------------

def test_at28_two_identical_choices_at_once(scenario_run):
    async def test(s):
        session = await s.create()
        await s.to(session, "medical")
        calls = await asyncio.gather(*[s.choose(session, "demo-med-1") for _ in range(5)])
        assert sorted(c.status for c in calls) == [200, 409, 409, 409, 409]
        winner = next(c for c in calls if c.status == 200)
        assert winner.closing["data"]["planning_type"] == "travel_arrangements"
        assert scripted_agents.invocations["travel"] == 1
        await s.nothing_is_written_any_more(session)
    scenario_run(test)


def test_at29_different_decisions_at_once(scenario_run):
    async def test(s):
        session = await s.create()
        await s.to(session, "medical")
        calls = await asyncio.gather(
            s.choose(session, "demo-med-1"), s.choose(session, "demo-med-2"),
            s.say(session, json.dumps({"type": "redo", "target_node": "medical_dept"})), s.say(session, "hello"))
        assert sorted(c.status for c in calls) == [200, 409, 409, 409]
        assert calls[0].status == 200
        state = await s.server.graph.aget_state(s.config(session))
        assert state.next == ("logistics_dept",) and state.values["final_selected_medical_plan"].id == "demo-med-1"
        assert scripted_agents.invocations["medical"] == 1
    scenario_run(test)


def test_at30_a_request_during_a_run_is_refused_without_touching_the_checkpoint(scenario_run):
    async def test(s):
        session = await s.create()
        s.gate.hold("medical")
        first = asyncio.create_task(s.call(session, scenario.DEMO_REQUEST).run())
        await s.gate.entered.wait()
        await s.competing_requests_are_refused(session)
        s.gate.release.set()
        assert (await first).closing["type"] == "interrupt"
        again = await s.say(session, "hello")
        assert again.status == 200 and again.closing["data"]["message"] == main.HOLD_NOTE      # R3
    scenario_run(test)


def test_other_sessions_of_the_same_user_are_independent(scenario_run, monkeypatch):
    # 2026-12-05: the per-user active-run limit (default 1, rate_limit.py) is raised here so that session state
    # independence is still checked; the default refusal is test_rate_limit_20261205.py::test_one_active_run_per_user.
    monkeypatch.setenv("GOWELL_MAX_ACTIVE_RUNS_PER_USER", "2")

    async def test(s):
        one, two = await s.create(), await s.create()
        s.gate.hold("medical")
        first = asyncio.create_task(s.call(one, scenario.DEMO_REQUEST).run())
        await s.gate.entered.wait()
        s.gate.label = None
        assert (await s.say(two, scenario.DEMO_REQUEST)).closing["type"] == "interrupt"
        s.gate.release.set()
        await first
    scenario_run(test)


def test_one_active_run_per_user_across_sessions_by_default(scenario_run):
    """2026-12-05 rate limits: a second session of the same user cannot start a run while the first runs (429 with
    Retry-After, no run, no checkpoint write); the same session stays 409; another user is unaffected."""
    async def test(s):
        one, two = await s.create(), await s.create()
        other_user = await s.create("uid-B")
        s.gate.hold("medical")
        first = asyncio.create_task(s.call(one, scenario.DEMO_REQUEST).run())
        await s.gate.entered.wait()
        before = len(s.calls)
        refused = await s.say(two, scenario.DEMO_REQUEST)
        assert refused.status == 429 and json.loads(refused.text) == {"detail": main.ACTIVE_RUN_MESSAGE}
        assert len(s.calls) == before and not s.runs.holds(s.thread(two))
        assert (await s.say(one, "hello")).status == 409                       # same session: unchanged answer
        s.gate.label = None
        assert (await s.say(other_user, scenario.DEMO_REQUEST, "uid-B")).closing["type"] == "interrupt"
        s.gate.release.set()
        await first
        assert (await s.say(two, scenario.DEMO_REQUEST)).closing["type"] == "interrupt"   # free again afterwards
    scenario_run(test)


def test_a_busy_session_of_another_user_is_still_not_found(scenario_run):
    async def test(s):
        session = await s.create("uid-B")
        s.gate.hold("medical")
        first = asyncio.create_task(s.call(session, scenario.DEMO_REQUEST, "uid-B").run())
        await s.gate.entered.wait()
        foreign, missing = await s.say(session, "x", "uid-A"), await s.say(str(uuid.uuid4()), "x", "uid-A")
        assert (foreign.status, foreign.text) == (missing.status, missing.text)
        assert foreign.status == 404
        s.gate.release.set()
        await first
    scenario_run(test)


def test_a_refused_request_takes_no_lock(scenario_run):
    async def test(s):
        session = await s.create()
        assert (await s.say(str(uuid.uuid4()), "x")).status == 404
        mismatch = Call("/chat/stream", {"session_id": session, "user_input": "x", "user_id": "uid-B"})
        assert (await mismatch.run()).status == 403
        assert s.runs._held == {}
    scenario_run(test)


# --- AT-51, AT-52 ----------------------------------------------------------------------

def test_at52a_disconnect_while_a_node_waits(scenario_run):
    async def test(s):
        session = await s.create()
        s.gate.hold("medical")
        call = s.call(session, scenario.DEMO_REQUEST)
        task = asyncio.create_task(call.run())
        await s.gate.entered.wait()
        call.gone.set()
        await asyncio.wait({task}, timeout=5)
        assert task.done()                                     # the response is over ...
        await s.stays_held(session)                            # ... the run is not
        assert s.gate.cancelled == 0
        await s.competing_requests_are_refused(session)
        s.gate.release.set()
        await s.released(session)
        await s.nothing_is_written_any_more(session)
        closing = (await s.say(session, "I am back")).closing
        assert closing["type"] == "interrupt" and closing["data"]["planning_type"] == "medical_plans"
        assert closing["data"]["message"] == main.HOLD_NOTE and closing["data"]["output"]
        assert (await s.choose(session, "demo-med-1")).closing["data"]["planning_type"] == "travel_arrangements"
        assert scripted_agents.invocations["medical"] == 1
    scenario_run(test)


def test_at52b_disconnect_while_send_is_paused(scenario_run):
    async def test(s):
        session = await s.create()
        s.gate.hold("medical")
        call = s.call(session, scenario.DEMO_REQUEST)
        call.sending.clear()
        task = asyncio.create_task(call.run())
        await s.gate.entered.wait()
        await asyncio.wait_for(call.blocked_in_send.wait(), 5)
        call.gone.set()
        await asyncio.wait({task}, timeout=5)
        await s.stays_held(session)
        await s.competing_requests_are_refused(session)
        s.gate.release.set()
        await s.released(session)
        await s.nothing_is_written_any_more(session)
        assert (await s.say(session, "back")).closing["data"]["planning_type"] == "medical_plans"
    scenario_run(test)


def test_at52c_disconnect_before_the_first_chunk(scenario_run):
    async def test(s):
        session = await s.create()
        call = s.call(session, scenario.DEMO_REQUEST)
        call.gone.set()                                        # gone before anything is sent
        await call.run()
        await s.released(session)
        await s.nothing_is_written_any_more(session)
        assert s.runs._held == {}
        assert (await s.say(session, "back")).closing["data"]["planning_type"] == "medical_plans"
    scenario_run(test)


def test_at52d_disconnect_during_the_write_of_a_choice(scenario_run):
    async def test(s):
        session = await s.create()
        await s.to(session, "medical")
        entered, go = asyncio.Event(), asyncio.Event()
        original = type(s.saver).aput

        async def slow_aput(config, *args, **kwargs):
            entered.set()
            await go.wait()
            return await original(s.saver, config, *args, **kwargs)
        s.saver.aput = slow_aput
        fence_checkpointer(s.saver)
        call = s.call(session, json.dumps({"type": "select", "selected_id": "demo-med-1"}))
        task = asyncio.create_task(call.run())
        await asyncio.wait_for(entered.wait(), 5)
        call.gone.set()
        await asyncio.wait({task}, timeout=5)
        await s.stays_held(session)
        before = s.fingerprint(session)
        assert (await s.say(session, "hello")).status == 409
        assert s.fingerprint(session) == before
        go.set()
        await s.released(session)
        await s.nothing_is_written_any_more(session)
        state = await s.server.graph.aget_state(s.config(session))
        assert state.next == ("logistics_dept",) and state.values["final_selected_medical_plan"].id == "demo-med-1"
    scenario_run(test)


def test_at52e_disconnect_during_the_reapproval_of_an_unverified_pair(scenario_run, monkeypatch):
    async def test(s):
        session = await s.create()
        await s.to(session, "logistics")
        # An old session: its pair has no accepted PASS, so the approval verifies it again.
        accepted = main.is_pass_for
        monkeypatch.setattr(main, "is_pass_for", lambda *args: False)
        verified = scripted_agents.invocations["verifier:travel"]
        s.gate.hold("verifier:travel")
        call = s.call(session, json.dumps({"type": "select", "selected_id": "demo-diet-1"}))
        task = asyncio.create_task(call.run())
        await asyncio.wait_for(s.gate.entered.wait(), 5)
        call.gone.set()
        await asyncio.wait({task}, timeout=5)
        await s.stays_held(session)
        await s.competing_requests_are_refused(session)
        s.gate.release.set()
        await s.released(session)
        await s.nothing_is_written_any_more(session)
        monkeypatch.setattr(main, "is_pass_for", accepted)
        assert scripted_agents.invocations["verifier:travel"] == verified + 1
        state = await s.server.graph.aget_state(s.config(session))
        assert state.next == ("finalize",) and state.values.get("final_proposal") is None       # asked again, not approved
        assert (await s.choose(session, "demo-diet-1")).closing["type"] == "result"
    scenario_run(test)


def test_at52f_shutdown_during_a_run(scenario_run):
    async def test(s):
        session = await s.create()
        s.gate.hold("medical")
        call = s.call(session, scenario.DEMO_REQUEST)
        task = asyncio.create_task(call.run())
        await s.gate.entered.wait()
        runs, thread = s.runs, s.thread(session)
        (run,) = runs._held.values()
        await runs.shutdown()
        assert run.task.done() and run.cancel_requests == 1 and s.gate.cancelled == 1
        assert not runs.holds(thread)
        await asyncio.wait({task}, timeout=5)
        assert task.done() and call.closing["type"] == "error"
        await s.nothing_is_written_any_more(session)
    scenario_run(test, limit=60, confirmation=5)


def test_at51_a_failing_provider_releases_the_session(scenario_run, monkeypatch):
    async def test(s):
        session = await s.create()

        async def broken(*args, **kwargs):
            raise RuntimeError("provider down")
        monkeypatch.setattr(main, "_prepare_stream_input", broken)
        call = await s.say(session, "x")
        assert call.closing == {"type": "error", "content": "Something went wrong while planning. Please try again."}
        assert s.runs._held == {}
    scenario_run(test)


# --- AT-57, AT-58 and NF-25 with a real interrupted run -----------------------------------

def test_at57_a_run_over_the_limit_is_stopped_and_the_interrupted_session_recovers(scenario_run):
    async def test(s):
        session = await s.create()
        s.gate.hold("medical")
        call = s.call(session, scenario.DEMO_REQUEST)
        await asyncio.wait_for(call.run(), 20)
        assert call.closing == {"type": "error", "content": main.STOPPED_NOTE}
        assert s.gate.cancelled == 1
        assert not s.runs.holds(s.thread(session))
        await s.nothing_is_written_any_more(session)

        # NF-25: the user is not trapped, and nothing was approved or skipped.
        s.gate.label = None
        before = s.fingerprint(session)
        for _ in range(2):
            assert (await s.say(session, "hello?")).closing == {
                "type": "interrupted", "step": "medical_dept", "content": main.INTERRUPTED_NOTE}
        assert (await s.choose(session, "demo-med-1")).closing["type"] == "error"
        assert s.fingerprint(session) == before
        redo = await s.say(session, json.dumps({"type": "redo", "target_node": "medical_dept"}))
        assert redo.closing["data"]["planning_type"] == "medical_plans" and redo.closing["data"]["output"]
        state = await s.server.graph.aget_state(s.config(session))
        assert state.next == ("travel_dept",) and state.values["user_input"] == scenario.DEMO_REQUEST
        for pick in ("demo-med-1", "demo-htl-1"):
            await s.choose(session, pick)
        assert (await s.choose(session, "demo-diet-1")).closing["type"] == "result"
    scenario_run(test, limit=1.0, confirmation=5)


@pytest.mark.parametrize("stage, label, pick, pause", [
    ("medical", "travel", "demo-med-1", "travel_dept"),
    ("travel", "logistics", "demo-htl-1", "logistics_dept"),
])
def test_at57_a_later_step_stopped_at_the_limit_returns_to_its_pause(scenario_run, stage, label, pick, pause):
    async def test(s):
        session = await s.create()
        await s.to(session, stage)
        s.gate.hold(label)
        call = s.call(session, json.dumps({"type": "select", "selected_id": pick}))
        await asyncio.wait_for(call.run(), 20)
        assert call.closing == {"type": "error", "content": main.STOPPED_NOTE} and s.gate.cancelled == 1
        await s.nothing_is_written_any_more(session)
        s.gate.label = None
        state = await s.server.graph.aget_state(s.config(session))
        assert state.next == (pause,) and state.values.get("final_proposal") is None
        assert (await s.say(session, "hello")).closing["type"] == "interrupt"                 # asks again
        assert (await s.choose(session, pick)).closing["type"] == "interrupt"
    scenario_run(test, limit=1.0, confirmation=5)


def test_at58_a_run_that_cannot_be_stopped_keeps_its_session(scenario_run, caplog):
    async def test(s):
        session = await s.create()
        s.gate.ignore_cancel = True
        s.gate.hold("medical")
        call = s.call(session, scenario.DEMO_REQUEST)
        await asyncio.wait_for(call.run(), 20)
        assert call.closing == {"type": "error", "content": main.RECOVERY_MESSAGE}
        thread = s.thread(session)
        assert s.runs.recovery_required(thread)
        before = len(s.calls)
        for text in ("hello", json.dumps({"type": "redo", "target_node": "medical_dept"})):
            other = await s.say(session, text)
            assert other.status == 409 and json.loads(other.text) == {"detail": main.RECOVERY_MESSAGE}
        assert len(s.calls) == before
        run = s.runs._held[thread]
        assert run.state is RunState.RECOVERY_REQUIRED and run.cancel_requests == 1

        s.gate.label = "nothing"
        fresh = await s.create()
        assert (await s.say(fresh, scenario.DEMO_REQUEST)).closing["type"] == "interrupt"     # others go on
        for secret in (session, thread, "uid-A", scenario.DEMO_REQUEST):
            assert secret not in caplog.text
        assert "not confirmed" in caplog.text
        s.gate.ignore_cancel = False
        s.gate.release.set()
        await asyncio.wait({run.task}, timeout=10)
        assert (await s.say(session, "hello")).status == 409                                  # still refused
    scenario_run(test, limit=1.0, confirmation=1.0)


def test_at59_consecutive_runs_do_not_add_up(scenario_run):
    async def test(s):
        session = await s.create()
        for text in (scenario.DEMO_REQUEST, json.dumps({"type": "select", "selected_id": "demo-med-1"})):
            s.gate.hold("medical" if text == scenario.DEMO_REQUEST else "travel")
            task = asyncio.create_task(s.call(session, text).run())
            await s.gate.entered.wait()
            await asyncio.sleep(1.2)                                                          # 2.4 s together
            s.gate.release.set()
            assert (await task).closing["type"] == "interrupt"
        assert s.gate.cancelled == 0
    scenario_run(test, limit=2.0, confirmation=2)
