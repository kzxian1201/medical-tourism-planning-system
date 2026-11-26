# ai_service/test/agentic/test_session_ownership.py
"""Session registry rules at unit level (parts of AT-12, AT-19, AT-20, AT-45, AT-48).

The registry is not connected to a route yet, so nothing here shows that the API
is protected. The API tests belong to the Wave 2 cutover.
"""
import dataclasses
import threading
import uuid

import pytest

from ai_service.src.agentic import session_registry
from ai_service.src.agentic.session_registry import MemorySessionRegistry, SessionNotFound, SessionStatus
from ai_service.src.auth.identity import VerifiedIdentity

A = VerifiedIdentity(uid="uid-A", auth_time=1, issued_at=1, expires_at=2)
B = VerifiedIdentity(uid="uid-B", auth_time=1, issued_at=1, expires_at=2)


@pytest.fixture
def registry():
    return MemorySessionRegistry()


def test_the_owner_can_resolve_the_session(registry):
    made = registry.create(A)
    assert registry.resolve(A, made.session_id) == made


def test_ids_are_server_made_unpredictable_and_unrelated(registry):
    made = [registry.create(A) for _ in range(200)]
    ids = [m.session_id for m in made] + [m.thread_id for m in made]
    assert len(set(ids)) == 400
    assert all(uuid.UUID(i).version == 4 for i in ids)
    assert all("uid-A" not in i for i in ids)


def test_creation_takes_nothing_from_the_client(registry):
    with pytest.raises(TypeError):
        registry.create(A, "chosen-session")
    with pytest.raises(TypeError):
        registry.create(A, thread_id="chosen-thread")


def test_another_user_gets_the_same_error_as_for_an_unknown_session(registry):
    made = registry.create(B)
    errors = []
    for session_id in (made.session_id, str(uuid.uuid4())):
        with pytest.raises(SessionNotFound) as caught:
            registry.resolve(A, session_id)
        errors.append((str(caught.value), caught.value.args))
    assert errors[0] == errors[1]
    assert made.session_id not in errors[0][0]


@pytest.mark.parametrize("status", [SessionStatus.DELETING, SessionStatus.DELETED])
def test_a_deleted_session_is_not_found_for_its_owner(registry, status):
    made = registry.create(A)
    key = ("uid-A", made.session_id)
    registry._records[key] = dataclasses.replace(registry._records[key], status=status)
    with pytest.raises(SessionNotFound):
        registry.resolve(A, made.session_id)
    assert registry.list_owned(A) == []


def test_the_internal_thread_id_is_not_a_session_id(registry):
    made = registry.create(A)
    with pytest.raises(SessionNotFound):
        registry.resolve(A, made.thread_id)
    with pytest.raises(SessionNotFound):
        registry.resolve(B, made.thread_id)


@pytest.mark.parametrize("value", ["", " ", "uid-B:x", "../x", "a" * 10_000, None, 7, b"x", ["x"], {"a": 1}, ("uid-B", "x")])
def test_unusual_ids_are_not_found(registry, value):
    with pytest.raises(SessionNotFound):
        registry.resolve(A, value)


def test_a_string_subclass_cannot_change_the_comparison(registry):
    made = registry.create(B)

    class Anything(str):
        def __eq__(self, other):
            return True

        def __hash__(self):
            return hash(made.session_id)
    with pytest.raises(SessionNotFound):
        registry.resolve(A, Anything("x"))


def test_failed_lookups_allocate_nothing(registry):
    registry.create(B)
    for _ in range(100):
        with pytest.raises(SessionNotFound):
            registry.resolve(A, str(uuid.uuid4()))
    assert len(registry._records) == 1


def test_at45_the_same_public_id_for_two_users_is_two_threads(registry):
    made = registry.create(A)
    source = registry._records[("uid-A", made.session_id)]
    registry._records[("uid-B", made.session_id)] = dataclasses.replace(
        source, owner_uid="uid-B", thread_id=str(uuid.uuid4()))
    a, b = registry.resolve(A, made.session_id), registry.resolve(B, made.session_id)
    assert a.session_id == b.session_id and a.thread_id != b.thread_id and a.reference != b.reference


@pytest.mark.parametrize("identity", [None, "uid-A", {"uid": "uid-A"}, object(),
                                      dataclasses.make_dataclass("Fake", ["uid"])("uid-A")])
def test_only_a_verified_identity_is_accepted(registry, identity):
    made = registry.create(A)
    for call in (lambda: registry.create(identity), lambda: registry.resolve(identity, made.session_id),
                 lambda: registry.list_owned(identity)):
        with pytest.raises(TypeError):
            call()


def test_no_public_function_finds_a_session_without_an_identity():
    public = [n for n in vars(MemorySessionRegistry) if not n.startswith("_")]
    assert sorted(public) == ["create", "list_owned", "resolve"]
    for name in public:
        assert getattr(MemorySessionRegistry, name).__code__.co_varnames[1] == "identity"


def test_listing_is_per_user(registry):
    mine, _ = registry.create(A), registry.create(B)
    assert registry.list_owned(A) == [mine.session_id]


def test_references_and_representations_reveal_no_id(registry):
    made = registry.create(A)
    record = registry._records[("uid-A", made.session_id)]
    for text in (made.reference, repr(made), f"{made}", repr(record)):
        for secret in ("uid-A", made.session_id, made.thread_id, made.session_id[:8], made.thread_id[:8]):
            assert secret not in text
    assert MemorySessionRegistry()._reference_key != registry._reference_key


def test_a_restart_loses_every_session(registry):
    """Stated limit of the memory registry, not a feature."""
    made = registry.create(A)
    with pytest.raises(SessionNotFound):
        MemorySessionRegistry().resolve(A, made.session_id)
    assert "lost on restart" in session_registry.__doc__


def test_concurrent_creation_keeps_every_record(registry):
    threads = [threading.Thread(target=lambda: [registry.create(A) for _ in range(50)]) for _ in range(8)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert len(set(registry.list_owned(A))) == 400
