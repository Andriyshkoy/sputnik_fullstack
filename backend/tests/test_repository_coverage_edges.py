import asyncio
import os
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy.exc import IntegrityError

BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT))

os.environ.setdefault("POSTGRES_USER", "test")
os.environ.setdefault("POSTGRES_PASSWORD", "test")
os.environ.setdefault("POSTGRES_HOST", "localhost")
os.environ.setdefault("PGPORT", "5432")
os.environ.setdefault("POSTGRES_DB", "test")

from src.domain.processing_jobs import (  # noqa: E402
    FILE_PROCESSING_JOB_TYPE,
    PROCESSING_JOB_FAILED,
    PROCESSING_JOB_PENDING,
    PROCESSING_JOB_PROCESSING,
    PROCESSING_JOB_SUCCEEDED,
)
from src.models import Alert, ProcessingJob, StoredFile  # noqa: E402
from src.repositories import alerts as alert_repository  # noqa: E402
from src.repositories import files as file_repository  # noqa: E402
from src.repositories import processing_jobs as job_repository  # noqa: E402

FIXED_NOW = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)


class ScalarResult:
    def __init__(self, value):
        self.value = value

    def scalar_one_or_none(self):
        return self.value

    def scalar_one(self):
        if self.value is None:
            raise AssertionError("expected one scalar value")
        return self.value

    def scalars(self):
        return self

    def all(self):
        return self.value


def make_file(file_id: str = "file-1") -> StoredFile:
    return StoredFile(
        id=file_id,
        title="Sample",
        original_name="sample.txt",
        stored_name=f"{file_id}.txt",
        mime_type="text/plain",
        size=6,
        processing_status="uploaded",
    )


def make_job(
    *,
    job_id: int = 1,
    job_type: str = FILE_PROCESSING_JOB_TYPE,
    status: str = PROCESSING_JOB_PENDING,
    attempts: int = 0,
    max_attempts: int = 3,
    available_at: datetime | None = None,
    started_at: datetime | None = None,
) -> ProcessingJob:
    return ProcessingJob(
        id=job_id,
        file_id=f"file-{job_id}",
        job_type=job_type,
        status=status,
        attempts=attempts,
        max_attempts=max_attempts,
        available_at=available_at,
        started_at=started_at,
    )


def integrity_error(orig) -> IntegrityError:
    return IntegrityError("insert into alerts", {}, orig)


def test_add_alert_local_dedupe_returns_existing_when_session_has_no_execute():
    existing = Alert(
        id=12,
        file_id="file-1",
        level="critical",
        message="File processing failed",
        dedupe_key="terminal:file-1",
    )

    class LocalSession:
        def __init__(self):
            self.added = [existing]

        def add(self, item):
            pytest.fail("duplicate local alert should not be appended")

    alert = asyncio.run(
        alert_repository.add_alert(
            LocalSession(),
            file_id="file-1",
            level="critical",
            message="File processing failed",
            dedupe_key="terminal:file-1",
        )
    )

    assert alert is existing


def test_create_alert_dedupe_unique_violation_reraises_when_existing_row_missing():
    class OrigWithDedupe:
        sqlstate = alert_repository.UNIQUE_VIOLATION_SQLSTATE
        constraint_name = alert_repository.DEDUPE_INDEX_NAME

    error = integrity_error(OrigWithDedupe())

    class MissingExistingSession:
        def __init__(self):
            self.execute_calls = 0

        async def execute(self, statement):
            self.execute_calls += 1
            if self.execute_calls == 1:
                raise error
            return ScalarResult(None)

    session = MissingExistingSession()

    with pytest.raises(IntegrityError) as exc_info:
        asyncio.run(
            alert_repository.create_alert(
                session,
                file_id="file-1",
                level="info",
                message="File processed successfully",
                dedupe_key="terminal:file-1",
            )
        )

    assert exc_info.value is error
    assert session.execute_calls == 2


def test_file_repository_get_create_update_and_delete_branches():
    file_item = make_file()
    processing_job = make_job()

    class FileSession:
        def __init__(self):
            self.added = []
            self.deleted = []

        async def get(self, model, item_id):
            if model is StoredFile and item_id == file_item.id:
                return file_item
            return None

        def add(self, item):
            self.added.append(item)

        async def delete(self, item):
            self.deleted.append(item)

    session = FileSession()

    fetched = asyncio.run(file_repository.get_file(session, file_item.id))
    created = asyncio.run(
        file_repository.create_file(
            session,
            file_item,
            processing_job=processing_job,
        )
    )
    created_without_job = asyncio.run(
        file_repository.create_file(
            session,
            make_file("file-2"),
        )
    )
    missing_update = asyncio.run(
        file_repository.update_file_title(session, "missing", "Updated")
    )
    updated = asyncio.run(
        file_repository.update_file_title(session, file_item.id, "Updated")
    )
    missing_delete = asyncio.run(file_repository.delete_file(session, "missing"))
    deleted = asyncio.run(file_repository.delete_file(session, file_item.id))

    assert fetched is file_item
    assert created is file_item
    assert created_without_job.id == "file-2"
    assert session.added == [file_item, processing_job, created_without_job]
    assert missing_update is None
    assert updated is file_item
    assert file_item.title == "Updated"
    assert missing_delete is None
    assert deleted is file_item
    assert session.deleted == [file_item]


def test_processing_job_repository_helper_and_predicate_edges():
    wrong_type = make_job(job_type="other")
    pending = make_job()

    assert job_repository._utcnow().tzinfo is UTC
    assert job_repository._truncate_error("x" * 1001) == "x" * 1000
    assert (
        job_repository._is_runnable_file_processing_job(wrong_type, FIXED_NOW)
        is False
    )
    assert job_repository._is_runnable_file_processing_job(pending, FIXED_NOW) is True

    new_job = job_repository.new_file_processing_job("file-9")
    assert new_job.file_id == "file-9"
    assert new_job.job_type == FILE_PROCESSING_JOB_TYPE
    assert new_job.status == PROCESSING_JOB_PENDING


def test_processing_job_repository_lists_runnable_ids_with_limit(monkeypatch):
    class ListSession:
        async def execute(self, statement):
            return ScalarResult([3, 4])

    session = ListSession()
    monkeypatch.setattr(job_repository, "_utcnow", lambda: FIXED_NOW)

    job_ids = asyncio.run(
        job_repository.list_runnable_file_processing_job_ids(session, limit=2)
    )

    assert job_ids == [3, 4]


def test_processing_job_get_for_update_falls_back_for_fake_sessions():
    job = make_job()

    class TypeErrorSession:
        def __init__(self):
            self.calls = []

        async def get(self, model, item_id, **kwargs):
            self.calls.append(kwargs)
            if kwargs:
                raise TypeError("fake session does not support with_for_update")
            return job

    session = TypeErrorSession()

    assert asyncio.run(job_repository._get_job_for_update(session, job.id)) is job
    assert session.calls == [{"with_for_update": True}, {}]


def test_processing_job_mark_succeeded_and_failed_missing_noops(monkeypatch):
    job = make_job(
        status=PROCESSING_JOB_PROCESSING,
        attempts=1,
        started_at=FIXED_NOW - timedelta(seconds=1),
    )

    class JobSession:
        async def get(self, model, item_id):
            if model is ProcessingJob and item_id == job.id:
                return job
            return None

    session = JobSession()
    monkeypatch.setattr(job_repository, "_utcnow", lambda: FIXED_NOW)

    asyncio.run(job_repository.mark_file_processing_job_succeeded(session, job.id))
    asyncio.run(job_repository.mark_file_processing_job_succeeded(session, 999))
    asyncio.run(job_repository.mark_file_processing_job_failed(session, 999, "missing"))

    assert job.status == PROCESSING_JOB_SUCCEEDED
    assert job.finished_at == FIXED_NOW
    assert job.available_at is None
    assert job.last_error is None
    assert job.last_error_at is None


def test_processing_job_claim_rejects_missing_and_unavailable_jobs(monkeypatch):
    future_job = make_job(
        status=PROCESSING_JOB_FAILED,
        attempts=1,
        available_at=FIXED_NOW + timedelta(seconds=1),
    )

    class JobSession:
        async def get(self, model, item_id, **kwargs):
            if model is ProcessingJob and item_id == future_job.id:
                return future_job
            return None

    session = JobSession()
    monkeypatch.setattr(job_repository, "_utcnow", lambda: FIXED_NOW)

    assert asyncio.run(job_repository.claim_file_processing_job(session, 999)) is None
    assert (
        asyncio.run(job_repository.claim_file_processing_job(session, future_job.id))
        is None
    )
    assert future_job.status == PROCESSING_JOB_FAILED
    assert future_job.attempts == 1
