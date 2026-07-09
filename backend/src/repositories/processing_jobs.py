from datetime import UTC, datetime, timedelta

from sqlalchemy import and_, or_, select
from src.domain.processing_jobs import (
    FILE_PROCESSING_JOB_TYPE,
    PROCESSING_JOB_FAILED,
    PROCESSING_JOB_LEASE_TIMEOUT_SECONDS,
    PROCESSING_JOB_MAX_ATTEMPTS,
    PROCESSING_JOB_PENDING,
    PROCESSING_JOB_PROCESSING,
    PROCESSING_JOB_RETRY_BACKOFF_SECONDS,
    PROCESSING_JOB_SUCCEEDED,
)
from src.models import ProcessingJob


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _truncate_error(error: str) -> str:
    return error[:1000]


def _lease_cutoff(now: datetime) -> datetime:
    return now - timedelta(seconds=PROCESSING_JOB_LEASE_TIMEOUT_SECONDS)


def _retry_available_at(now: datetime) -> datetime:
    return now + timedelta(seconds=PROCESSING_JOB_RETRY_BACKOFF_SECONDS)


def _is_file_processing_job_available(job: ProcessingJob, now: datetime) -> bool:
    return job.available_at is None or job.available_at <= now


def _is_stale_processing_job(job: ProcessingJob, now: datetime) -> bool:
    return (
        job.status == PROCESSING_JOB_PROCESSING
        and job.started_at is not None
        and job.started_at <= _lease_cutoff(now)
    )


def _is_runnable_file_processing_job(job: ProcessingJob, now: datetime) -> bool:
    if job.job_type != FILE_PROCESSING_JOB_TYPE:
        return False
    if job.attempts >= job.max_attempts:
        return False
    if not _is_file_processing_job_available(job, now):
        return False
    if job.status in (PROCESSING_JOB_PENDING, PROCESSING_JOB_FAILED):
        return True
    return _is_stale_processing_job(job, now)


def _runnable_file_processing_job_filter(now: datetime):
    return (
        ProcessingJob.job_type == FILE_PROCESSING_JOB_TYPE,
        ProcessingJob.attempts < ProcessingJob.max_attempts,
        or_(
            ProcessingJob.available_at.is_(None),
            ProcessingJob.available_at <= now,
        ),
        or_(
            ProcessingJob.status.in_((PROCESSING_JOB_PENDING, PROCESSING_JOB_FAILED)),
            and_(
                ProcessingJob.status == PROCESSING_JOB_PROCESSING,
                ProcessingJob.started_at.is_not(None),
                ProcessingJob.started_at <= _lease_cutoff(now),
            ),
        ),
    )


def new_file_processing_job(file_id: str) -> ProcessingJob:
    return ProcessingJob(
        file_id=file_id,
        job_type=FILE_PROCESSING_JOB_TYPE,
        status=PROCESSING_JOB_PENDING,
        attempts=0,
        max_attempts=PROCESSING_JOB_MAX_ATTEMPTS,
    )


async def list_runnable_file_processing_job_ids(
    session,
    *,
    limit: int = 10,
) -> list[int]:
    now = _utcnow()
    statement = (
        select(ProcessingJob.id)
        .where(*_runnable_file_processing_job_filter(now))
        .order_by(ProcessingJob.created_at.asc(), ProcessingJob.id.asc())
        .limit(limit)
    )
    result = await session.execute(statement)
    return list(result.scalars().all())


async def _get_job_for_update(session, job_id: int) -> ProcessingJob | None:
    try:
        return await session.get(ProcessingJob, job_id, with_for_update=True)
    except TypeError:
        return await session.get(ProcessingJob, job_id)


async def claim_file_processing_job(
    session,
    job_id: int,
) -> ProcessingJob | None:
    now = _utcnow()
    job = await _get_job_for_update(session, job_id)
    if not job or not _is_runnable_file_processing_job(job, now):
        return None

    job.status = PROCESSING_JOB_PROCESSING
    job.attempts += 1
    job.started_at = now
    job.finished_at = None
    job.available_at = None
    job.last_error = None
    job.last_error_at = None
    return job


async def mark_file_processing_job_succeeded(
    session,
    job_id: int,
) -> None:
    job = await session.get(ProcessingJob, job_id)
    if not job:
        return

    job.status = PROCESSING_JOB_SUCCEEDED
    job.finished_at = _utcnow()
    job.available_at = None
    job.last_error = None
    job.last_error_at = None


async def mark_file_processing_job_failed(
    session,
    job_id: int,
    error: str,
) -> None:
    job = await session.get(ProcessingJob, job_id)
    if not job:
        return

    now = _utcnow()
    job.status = PROCESSING_JOB_FAILED
    job.finished_at = now
    job.available_at = _retry_available_at(now)
    job.last_error = _truncate_error(error)
    job.last_error_at = now
