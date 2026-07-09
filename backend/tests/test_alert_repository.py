import asyncio
import importlib
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy.exc import IntegrityError

BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT))

os.environ.setdefault("POSTGRES_USER", "test")
os.environ.setdefault("POSTGRES_PASSWORD", "test")
os.environ.setdefault("POSTGRES_HOST", "localhost")
os.environ.setdefault("PGPORT", "5432")
os.environ.setdefault("POSTGRES_DB", "test")

from src.domain.processing_jobs import terminal_alert_dedupe_key  # noqa: E402
from src.models import Alert  # noqa: E402
from src.repositories import alerts as alert_repository  # noqa: E402

write_terminal_alert = importlib.import_module(
    "src.services.file_processing"
).write_terminal_alert


class ScalarResult:
    def __init__(self, value):
        self.value = value

    def scalar_one_or_none(self):
        return self.value

    def scalar_one(self):
        if self.value is None:
            raise AssertionError("expected one scalar result")
        return self.value


class IntegrityOrig(Exception):
    def __init__(self, sqlstate: str, constraint_name: str):
        self.sqlstate = sqlstate
        self.constraint_name = constraint_name

    def __str__(self):
        return self.constraint_name


def integrity_error(sqlstate: str, constraint_name: str) -> IntegrityError:
    return IntegrityError(
        "insert into alerts",
        {},
        IntegrityOrig(sqlstate, constraint_name),
    )


def test_add_alert_dedupe_conflict_returns_existing_without_rollback():
    existing = Alert(
        id=7,
        file_id="file-1",
        level="info",
        message="File processed successfully",
        dedupe_key="terminal:file-1",
    )

    class ConflictSession:
        def __init__(self):
            self.execute_calls = 0
            self.rollback_called = False

        async def execute(self, statement):
            self.execute_calls += 1
            if self.execute_calls == 1:
                assert statement.is_insert
                return ScalarResult(None)
            return ScalarResult(existing)

        async def rollback(self):
            self.rollback_called = True

    session = ConflictSession()

    alert = asyncio.run(
        alert_repository.add_alert(
            session,
            file_id="file-1",
            level="info",
            message="File processed successfully",
            dedupe_key="terminal:file-1",
        )
    )

    assert alert is existing
    assert session.execute_calls == 2
    assert session.rollback_called is False


def test_add_alert_without_dedupe_keeps_duplicate_alerts_append_only():
    class AppendOnlySession:
        def __init__(self):
            self.added = []

        def add(self, item):
            self.added.append(item)

    session = AppendOnlySession()

    first = asyncio.run(
        alert_repository.add_alert(
            session,
            file_id="file-1",
            level="warning",
            message="same message",
        )
    )
    second = asyncio.run(
        alert_repository.add_alert(
            session,
            file_id="file-1",
            level="warning",
            message="same message",
        )
    )

    assert first is not second
    assert session.added == [first, second]


def test_create_alert_dedupe_unique_violation_returns_existing_without_lifecycle():
    existing = Alert(
        id=8,
        file_id="file-1",
        level="critical",
        message="File processing failed",
        dedupe_key="terminal:file-1",
    )

    class DedupeUniqueSession:
        def __init__(self):
            self.execute_calls = 0
            self.rollback_called = False
            self.commit_called = False
            self.refreshed = None

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def execute(self, statement):
            self.execute_calls += 1
            if self.execute_calls == 1:
                raise integrity_error(
                    alert_repository.UNIQUE_VIOLATION_SQLSTATE,
                    alert_repository.DEDUPE_INDEX_NAME,
                )
            return ScalarResult(existing)

        async def commit(self):
            self.commit_called = True

        async def rollback(self):
            self.rollback_called = True

        async def refresh(self, item):
            self.refreshed = item

    session = DedupeUniqueSession()

    alert = asyncio.run(
        alert_repository.create_alert(
            session,
            file_id="file-1",
            level="critical",
            message="File processing failed",
            dedupe_key="terminal:file-1",
        )
    )

    assert alert is existing
    assert session.rollback_called is False
    assert session.commit_called is False
    assert session.refreshed is None


def test_create_alert_without_dedupe_does_not_own_session_lifecycle():
    class LifecycleGuardSession:
        def __init__(self):
            self.added = None

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        def add(self, item):
            self.added = item

        async def flush(self):
            pytest.fail("repository should not flush")

        async def commit(self):
            pytest.fail("repository should not commit")

        async def rollback(self):
            pytest.fail("repository should not roll back")

    session = LifecycleGuardSession()

    alert = asyncio.run(
        alert_repository.create_alert(
            session,
            file_id="file-1",
            level="warning",
            message="same message",
        )
    )

    assert alert is session.added
    assert alert.file_id == "file-1"


@pytest.mark.parametrize(
    ("sqlstate", "constraint_name"),
    [
        ("23503", "fk_alerts_file_id_files"),
        ("23514", "ck_alerts_level"),
    ],
)
def test_create_alert_dedupe_fk_and_check_errors_are_not_masked_or_rolled_back(
    sqlstate,
    constraint_name,
):
    error = integrity_error(sqlstate, constraint_name)

    class ExecuteFailureSession:
        def __init__(self):
            self.execute_calls = 0
            self.rollback_called = False

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def execute(self, statement):
            self.execute_calls += 1
            raise error

        async def commit(self):
            pytest.fail("commit should not run after integrity failure")

        async def rollback(self):
            self.rollback_called = True

    session = ExecuteFailureSession()

    with pytest.raises(IntegrityError) as exc_info:
        asyncio.run(
            alert_repository.create_alert(
                session,
                file_id="missing-file",
                level="invalid-level",
                message="same message",
                dedupe_key="terminal:missing-file",
            )
        )

    assert exc_info.value is error
    assert session.execute_calls == 1
    assert session.rollback_called is False


def test_write_terminal_alert_inside_existing_session_survives_dedupe_conflict():
    file_item = SimpleNamespace(
        id="file-1",
        processing_status="processed",
        requires_attention=False,
        scan_details=None,
    )
    dedupe_key = terminal_alert_dedupe_key(file_item.id)
    existing = Alert(
        id=9,
        file_id=file_item.id,
        level="info",
        message="File processed successfully",
        dedupe_key=dedupe_key,
    )

    class PipelineSession:
        def __init__(self):
            self.execute_calls = 0
            self.commit_called = False
            self.rollback_called = False

        async def execute(self, statement):
            self.execute_calls += 1
            if self.execute_calls == 1:
                assert statement.is_insert
                return ScalarResult(None)
            return ScalarResult(existing)

        async def commit(self):
            self.commit_called = True

        async def rollback(self):
            self.rollback_called = True

    async def run_pipeline_style_write(session):
        file_item.processing_status = "processed"
        alert = await write_terminal_alert(session, file_item)
        await session.commit()
        return alert

    session = PipelineSession()

    alert = asyncio.run(run_pipeline_style_write(session))

    assert alert is existing
    assert file_item.processing_status == "processed"
    assert session.commit_called is True
    assert session.rollback_called is False
