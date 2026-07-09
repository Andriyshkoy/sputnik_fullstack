import asyncio
from pathlib import Path

from src.models import StoredFile
from src.workers.celery_app import TASK_OPTIONS, celery_app

from ..services import file_metadata_io as metadata_service

__all__ = [
    "celery_app",
    "process_file_processing_job",
    "process_pending_file_processing_jobs",
]

_worker_loop: asyncio.AbstractEventLoop | None = None


def _async_session_maker():
    from src.core.db import async_session_maker

    return async_session_maker()


def _storage_dir() -> Path:
    from src.core.settings import STORAGE_DIR

    return STORAGE_DIR


def _processing_service():
    from ..services import file_processing

    return file_processing


def run_in_worker_loop(coroutine):
    global _worker_loop
    if _worker_loop is None or _worker_loop.is_closed():
        _worker_loop = asyncio.new_event_loop()
        asyncio.set_event_loop(_worker_loop)
    return _worker_loop.run_until_complete(coroutine)


METADATA_CHUNK_SIZE = metadata_service.METADATA_CHUNK_SIZE


def _iter_file_chunks(path: Path, chunk_size: int | None = None):
    return metadata_service.iter_file_chunks(path, chunk_size or METADATA_CHUNK_SIZE)


def _read_text_metadata(path: Path) -> dict[str, int]:
    return metadata_service.read_text_metadata(
        path,
        chunk_size=METADATA_CHUNK_SIZE,
        chunk_reader=_iter_file_chunks,
    )


def _count_bytes_pattern(path: Path, pattern: bytes) -> int:
    return metadata_service.count_bytes_pattern(
        path,
        pattern,
        chunk_size=METADATA_CHUNK_SIZE,
        chunk_reader=_iter_file_chunks,
    )


def _build_file_metadata(
    file_item: StoredFile,
    stored_path: Path,
) -> dict[str, int | str]:
    return metadata_service.build_file_metadata(
        file_item,
        stored_path,
        chunk_size=METADATA_CHUNK_SIZE,
        text_metadata_reader=_read_text_metadata,
        pattern_counter=_count_bytes_pattern,
    )


def _apply_scan_result(file_item: StoredFile) -> None:
    from ..services.file_processing import apply_scan_result

    apply_scan_result(file_item)


async def _write_terminal_alert(session, file_item: StoredFile):
    from ..services.file_processing import write_terminal_alert

    return await write_terminal_alert(session, file_item)


async def _process_file_pipeline(file_id: str) -> bool:
    processing_service = _processing_service()

    return await processing_service.process_file_pipeline(
        file_id,
        session_maker=_async_session_maker,
        storage_dir=_storage_dir(),
        scan_applier=_apply_scan_result,
        metadata_builder=_build_file_metadata,
        terminal_alert_writer=_write_terminal_alert,
    )


async def _process_file_processing_job(job_id: int) -> None:
    processing_service = _processing_service()

    await processing_service.process_file_processing_job(
        job_id,
        session_maker=_async_session_maker,
        pipeline=_process_file_pipeline,
    )


async def _drain_pending_file_processing_jobs(limit: int = 10) -> int:
    processing_service = _processing_service()

    return await processing_service.drain_pending_file_processing_jobs(
        session_maker=_async_session_maker,
        limit=limit,
        job_processor=_process_file_processing_job,
    )


@celery_app.task(**TASK_OPTIONS)
def process_file_processing_job(job_id: int) -> None:
    run_in_worker_loop(_process_file_processing_job(job_id))


@celery_app.task(**TASK_OPTIONS)
def process_pending_file_processing_jobs(limit: int = 10) -> None:
    run_in_worker_loop(_drain_pending_file_processing_jobs(limit))
