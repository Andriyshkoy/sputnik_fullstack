import asyncio
import os
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import select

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
    PROCESSING_JOB_LEASE_TIMEOUT_SECONDS,
    PROCESSING_JOB_MAX_ATTEMPTS,
    PROCESSING_JOB_PENDING,
    PROCESSING_JOB_PROCESSING,
    PROCESSING_JOB_RETRY_BACKOFF_SECONDS,
)
from src.models import ProcessingJob  # noqa: E402
from src.repositories import processing_jobs as repository  # noqa: E402

FIXED_NOW = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)


class FakeJobSession:
    def __init__(self, *jobs: ProcessingJob) -> None:
        self.jobs = {job.id: job for job in jobs}
        self.commits = 0
        self.rollbacks = 0
        self.refreshes: list[int] = []
        self.lock_requests: list[bool | None] = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    async def get(self, model, item_id, **kwargs):
        if model is not ProcessingJob:
            return None
        self.lock_requests.append(kwargs.get("with_for_update"))
        return self.jobs.get(item_id)

    async def commit(self):
        self.commits += 1

    async def rollback(self):
        self.rollbacks += 1

    async def refresh(self, item):
        self.refreshes.append(item.id)


def make_job(
    *,
    job_id: int = 1,
    status: str = PROCESSING_JOB_PENDING,
    attempts: int = 0,
    max_attempts: int = PROCESSING_JOB_MAX_ATTEMPTS,
    available_at: datetime | None = None,
    started_at: datetime | None = None,
) -> ProcessingJob:
    return ProcessingJob(
        id=job_id,
        file_id=f"file-{job_id}",
        job_type=FILE_PROCESSING_JOB_TYPE,
        status=status,
        attempts=attempts,
        max_attempts=max_attempts,
        available_at=available_at,
        started_at=started_at,
    )


def test_duplicate_claim_does_not_reclaim_non_stale_processing_job(monkeypatch):
    job = make_job(
        status=PROCESSING_JOB_PROCESSING,
        attempts=1,
        started_at=FIXED_NOW - timedelta(seconds=5),
    )
    session = FakeJobSession(job)
    monkeypatch.setattr(repository, "_utcnow", lambda: FIXED_NOW)

    claimed = asyncio.run(repository.claim_file_processing_job(session, 1))

    assert claimed is None
    assert job.status == PROCESSING_JOB_PROCESSING
    assert job.attempts == 1
    assert session.commits == 0
    assert session.rollbacks == 0
    assert session.lock_requests == [True]


def test_stale_processing_job_can_be_reclaimed_after_lease_timeout(monkeypatch):
    old_started_at = FIXED_NOW - timedelta(
        seconds=PROCESSING_JOB_LEASE_TIMEOUT_SECONDS + 1
    )
    job = make_job(
        status=PROCESSING_JOB_PROCESSING,
        attempts=1,
        started_at=old_started_at,
    )
    session = FakeJobSession(job)
    monkeypatch.setattr(repository, "_utcnow", lambda: FIXED_NOW)

    claimed = asyncio.run(repository.claim_file_processing_job(session, 1))

    assert claimed is job
    assert job.status == PROCESSING_JOB_PROCESSING
    assert job.attempts == 2
    assert job.started_at == FIXED_NOW
    assert job.available_at is None
    assert job.finished_at is None
    assert job.last_error is None
    assert job.last_error_at is None
    assert session.commits == 0
    assert session.rollbacks == 0
    assert session.refreshes == []


def test_failed_job_gets_backoff_and_is_unavailable_until_available_at(monkeypatch):
    current_now = FIXED_NOW
    job = make_job(
        status=PROCESSING_JOB_PROCESSING,
        attempts=1,
        started_at=FIXED_NOW - timedelta(seconds=30),
    )
    session = FakeJobSession(job)
    monkeypatch.setattr(repository, "_utcnow", lambda: current_now)

    asyncio.run(
        repository.mark_file_processing_job_failed(
            session,
            1,
            "temporary outage",
        )
    )

    expected_available_at = FIXED_NOW + timedelta(
        seconds=PROCESSING_JOB_RETRY_BACKOFF_SECONDS
    )
    assert job.status == PROCESSING_JOB_FAILED
    assert job.available_at == expected_available_at
    assert job.last_error == "temporary outage"

    current_now = expected_available_at - timedelta(microseconds=1)
    claimed_too_early = asyncio.run(repository.claim_file_processing_job(session, 1))

    assert claimed_too_early is None
    assert job.status == PROCESSING_JOB_FAILED
    assert job.attempts == 1

    current_now = expected_available_at
    claimed = asyncio.run(repository.claim_file_processing_job(session, 1))

    assert claimed is job
    assert job.status == PROCESSING_JOB_PROCESSING
    assert job.attempts == 2
    assert job.started_at == expected_available_at
    assert job.available_at is None


def test_claim_respects_max_attempts_for_failed_and_stale_processing(monkeypatch):
    failed_job = make_job(
        job_id=1,
        status=PROCESSING_JOB_FAILED,
        attempts=PROCESSING_JOB_MAX_ATTEMPTS,
        available_at=FIXED_NOW - timedelta(seconds=1),
    )
    stale_processing_job = make_job(
        job_id=2,
        status=PROCESSING_JOB_PROCESSING,
        attempts=PROCESSING_JOB_MAX_ATTEMPTS,
        started_at=FIXED_NOW
        - timedelta(seconds=PROCESSING_JOB_LEASE_TIMEOUT_SECONDS + 1),
    )
    session = FakeJobSession(failed_job, stale_processing_job)
    monkeypatch.setattr(repository, "_utcnow", lambda: FIXED_NOW)

    failed_claim = asyncio.run(repository.claim_file_processing_job(session, 1))
    stale_claim = asyncio.run(repository.claim_file_processing_job(session, 2))

    assert failed_claim is None
    assert stale_claim is None
    assert failed_job.attempts == PROCESSING_JOB_MAX_ATTEMPTS
    assert stale_processing_job.attempts == PROCESSING_JOB_MAX_ATTEMPTS
    assert session.commits == 0
    assert session.rollbacks == 0


def test_scheduler_runnable_predicate_includes_processing_only_after_lease():
    recent_processing = make_job(
        status=PROCESSING_JOB_PROCESSING,
        attempts=1,
        started_at=FIXED_NOW
        - timedelta(seconds=PROCESSING_JOB_LEASE_TIMEOUT_SECONDS - 1),
    )
    stale_processing = make_job(
        job_id=2,
        status=PROCESSING_JOB_PROCESSING,
        attempts=1,
        started_at=FIXED_NOW
        - timedelta(seconds=PROCESSING_JOB_LEASE_TIMEOUT_SECONDS + 1),
    )
    failed_before_backoff = make_job(
        job_id=3,
        status=PROCESSING_JOB_FAILED,
        attempts=1,
        available_at=FIXED_NOW + timedelta(seconds=1),
    )
    failed_after_backoff = make_job(
        job_id=4,
        status=PROCESSING_JOB_FAILED,
        attempts=1,
        available_at=FIXED_NOW,
    )

    assert (
        repository._is_runnable_file_processing_job(recent_processing, FIXED_NOW)
        is False
    )
    assert (
        repository._is_runnable_file_processing_job(stale_processing, FIXED_NOW) is True
    )
    assert (
        repository._is_runnable_file_processing_job(failed_before_backoff, FIXED_NOW)
        is False
    )
    assert (
        repository._is_runnable_file_processing_job(failed_after_backoff, FIXED_NOW)
        is True
    )


def test_scheduler_query_contains_stale_processing_recovery_branch():
    statement = select(ProcessingJob.id).where(
        *repository._runnable_file_processing_job_filter(FIXED_NOW)
    )

    sql = str(statement.compile(compile_kwargs={"literal_binds": True}))

    assert "processing_jobs.available_at IS NULL" in sql
    assert "processing_jobs.status IN ('pending', 'failed')" in sql
    assert "processing_jobs.status = 'processing'" in sql
    assert "processing_jobs.started_at IS NOT NULL" in sql
    assert "processing_jobs.started_at <=" in sql
