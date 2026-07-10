import asyncio
import importlib
import os
import sys
from pathlib import Path

import pytest

BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT))

os.environ.setdefault("POSTGRES_USER", "test")
os.environ.setdefault("POSTGRES_PASSWORD", "test")
os.environ.setdefault("POSTGRES_HOST", "localhost")
os.environ.setdefault("PGPORT", "5432")
os.environ.setdefault("POSTGRES_DB", "test")

uow = importlib.import_module("src.services.uow")


class FakeSession:
    def __init__(self, *, commit_error: Exception | None = None) -> None:
        self.commit_error = commit_error
        self.commits = 0
        self.rollbacks = 0

    async def commit(self) -> None:
        self.commits += 1
        if self.commit_error is not None:
            raise self.commit_error

    async def rollback(self) -> None:
        self.rollbacks += 1


class FakeSessionContext:
    def __init__(self, session: FakeSession) -> None:
        self.session = session
        self.entered = False
        self.exited = False
        self.exit_exc_type = None

    async def __aenter__(self):
        self.entered = True
        return self.session

    async def __aexit__(self, exc_type, exc, tb):
        self.exited = True
        self.exit_exc_type = exc_type
        return False


def make_session_factory(session: FakeSession):
    context = FakeSessionContext(session)
    return lambda: context, context


def test_readonly_session_closes_without_commit_or_rollback_on_success():
    session = FakeSession()
    session_factory, context = make_session_factory(session)

    async def run():
        async with uow.readonly_session(session_factory) as active_session:
            assert active_session is session

    asyncio.run(run())

    assert context.entered is True
    assert context.exited is True
    assert session.commits == 0
    assert session.rollbacks == 0


def test_readonly_session_rolls_back_and_closes_on_body_exception():
    session = FakeSession()
    session_factory, context = make_session_factory(session)

    async def run():
        async with uow.readonly_session(session_factory):
            raise ValueError("readonly failed")

    with pytest.raises(ValueError, match="readonly failed"):
        asyncio.run(run())

    assert context.exited is True
    assert context.exit_exc_type is ValueError
    assert session.commits == 0
    assert session.rollbacks == 1


def test_transactional_session_commits_once_after_successful_block():
    session = FakeSession()
    session_factory, context = make_session_factory(session)

    async def run():
        async with uow.transactional_session(session_factory) as active_session:
            assert active_session is session
            assert session.commits == 0

    asyncio.run(run())

    assert context.exited is True
    assert session.commits == 1
    assert session.rollbacks == 0


def test_transactional_session_rolls_back_and_closes_on_body_exception():
    session = FakeSession()
    session_factory, context = make_session_factory(session)

    async def run():
        async with uow.transactional_session(session_factory):
            raise ValueError("body failed")

    with pytest.raises(ValueError, match="body failed"):
        asyncio.run(run())

    assert context.exited is True
    assert context.exit_exc_type is ValueError
    assert session.commits == 0
    assert session.rollbacks == 1


def test_transactional_session_rolls_back_when_commit_fails():
    error = RuntimeError("commit failed")
    session = FakeSession(commit_error=error)
    session_factory, context = make_session_factory(session)

    async def run():
        async with uow.transactional_session(session_factory):
            pass

    with pytest.raises(RuntimeError, match="commit failed") as exc_info:
        asyncio.run(run())

    assert exc_info.value is error
    assert context.exited is True
    assert context.exit_exc_type is RuntimeError
    assert session.commits == 1
    assert session.rollbacks == 1
