import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path
from typing import cast

from src.core.db import async_session_maker as default_session_maker
from src.core.settings import STORAGE_DIR
from src.domain import file_alerts as alert_rules
from src.domain import file_scan as scan_rules
from src.domain.errors import StoredFileNotFoundError
from src.models import StoredFile
from src.repositories import alerts as alert_repository
from src.repositories import processing_jobs as processing_job_repository
from src.storage.files import FileStorage

from . import file_metadata_io
from .uow import readonly_session, transactional_session

PUBLIC_PROCESSING_FAILURE_DETAIL = "file processing failed"

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class StoredFileMetadataSnapshot:
    id: str
    original_name: str
    stored_name: str
    mime_type: str
    size: int


def metadata_failure_detail() -> str:
    return PUBLIC_PROCESSING_FAILURE_DETAIL


def job_failure_detail(error: Exception) -> str:
    detail = f"{type(error).__name__}: {error}"
    return detail[:1000]


def apply_scan_result(file_item: StoredFile) -> None:
    result = scan_rules.scan_file(
        original_name=file_item.original_name,
        mime_type=file_item.mime_type,
        size=file_item.size,
    )
    file_item.processing_status = "processing"
    file_item.scan_status = result.status
    file_item.scan_details = result.details
    file_item.requires_attention = result.requires_attention


def terminal_alert_payload_for_file(file_item: StoredFile) -> tuple[str, str]:
    return alert_rules.terminal_alert_payload(
        processing_status=file_item.processing_status,
        requires_attention=file_item.requires_attention,
        scan_details=file_item.scan_details,
    )


async def write_terminal_alert(session, file_item: StoredFile):
    draft = alert_rules.terminal_alert_draft(
        file_id=file_item.id,
        processing_status=file_item.processing_status,
        requires_attention=file_item.requires_attention,
        scan_details=file_item.scan_details,
    )
    return await alert_repository.add_alert(
        session,
        file_id=file_item.id,
        level=draft.level,
        message=draft.message,
        dedupe_key=draft.dedupe_key,
    )


def metadata_snapshot_for_file(file_item: StoredFile) -> StoredFileMetadataSnapshot:
    return StoredFileMetadataSnapshot(
        id=file_item.id,
        original_name=file_item.original_name,
        stored_name=file_item.stored_name,
        mime_type=file_item.mime_type,
        size=file_item.size,
    )


async def mark_metadata_extraction_failed(
    file_id: str,
    *,
    session_maker=default_session_maker,
    terminal_alert_writer=write_terminal_alert,
) -> bool:
    async with transactional_session(session_maker) as session:
        file_item = await session.get(StoredFile, file_id)
        if not file_item:
            return False

        file_item.processing_status = "failed"
        file_item.scan_status = file_item.scan_status or "failed"
        file_item.scan_details = metadata_failure_detail()
        await terminal_alert_writer(session, file_item)
        return True


async def mark_metadata_extraction_succeeded(
    file_id: str,
    metadata: dict[str, int | str],
    *,
    session_maker=default_session_maker,
    terminal_alert_writer=write_terminal_alert,
) -> bool:
    async with transactional_session(session_maker) as session:
        file_item = await session.get(StoredFile, file_id)
        if not file_item:
            return False

        file_item.metadata_json = metadata
        file_item.processing_status = "processed"
        await terminal_alert_writer(session, file_item)
        return True


async def scan_file_for_threats(
    file_id: str,
    *,
    session_maker=default_session_maker,
    scan_applier: Callable[[StoredFile], None] = apply_scan_result,
) -> bool:
    async with transactional_session(session_maker) as session:
        file_item = await session.get(StoredFile, file_id)
        if not file_item:
            return False

        scan_applier(file_item)
        return True


async def extract_file_metadata(
    file_id: str,
    *,
    session_maker=default_session_maker,
    storage_dir: Path = STORAGE_DIR,
    metadata_builder: Callable[[StoredFile, Path], dict[str, int | str]] = (
        file_metadata_io.build_file_metadata
    ),
    terminal_alert_writer=write_terminal_alert,
) -> bool:
    async with readonly_session(session_maker) as session:
        file_item = await session.get(StoredFile, file_id)
        if not file_item:
            return False
        file_snapshot = metadata_snapshot_for_file(file_item)

    try:
        stored_path = FileStorage(storage_dir).require_path(file_snapshot.stored_name)
    except StoredFileNotFoundError:
        logger.warning(
            "Stored file is missing or outside storage during metadata "
            "extraction for file %s",
            file_snapshot.id,
            exc_info=True,
        )
        return await mark_metadata_extraction_failed(
            file_snapshot.id,
            session_maker=session_maker,
            terminal_alert_writer=terminal_alert_writer,
        )

    try:
        metadata = metadata_builder(cast(StoredFile, file_snapshot), stored_path)
    except Exception:
        logger.warning(
            "Metadata extraction failed for file %s",
            file_snapshot.id,
            exc_info=True,
        )
        return await mark_metadata_extraction_failed(
            file_snapshot.id,
            session_maker=session_maker,
            terminal_alert_writer=terminal_alert_writer,
        )

    return await mark_metadata_extraction_succeeded(
        file_snapshot.id,
        metadata,
        session_maker=session_maker,
        terminal_alert_writer=terminal_alert_writer,
    )


async def send_file_alert(
    file_id: str,
    *,
    session_maker=default_session_maker,
    terminal_alert_writer=write_terminal_alert,
) -> bool:
    async with transactional_session(session_maker) as session:
        file_item = await session.get(StoredFile, file_id)
        if not file_item:
            return False

        await terminal_alert_writer(session, file_item)
        return True


async def process_file_pipeline(
    file_id: str,
    *,
    session_maker=default_session_maker,
    storage_dir: Path = STORAGE_DIR,
    scan_applier: Callable[[StoredFile], None] = apply_scan_result,
    metadata_builder: Callable[[StoredFile, Path], dict[str, int | str]] = (
        file_metadata_io.build_file_metadata
    ),
    terminal_alert_writer=write_terminal_alert,
) -> bool:
    scanned = await scan_file_for_threats(
        file_id,
        session_maker=session_maker,
        scan_applier=scan_applier,
    )
    if not scanned:
        return False
    return await extract_file_metadata(
        file_id,
        session_maker=session_maker,
        storage_dir=storage_dir,
        metadata_builder=metadata_builder,
        terminal_alert_writer=terminal_alert_writer,
    )


async def process_file_processing_job(
    job_id: int,
    *,
    session_maker=default_session_maker,
    pipeline: Callable[[str], Awaitable[bool]] | None = None,
) -> None:
    async with transactional_session(session_maker) as session:
        job = await processing_job_repository.claim_file_processing_job(
            session,
            job_id,
        )
        if not job:
            return
        claimed_job_id = job.id
        file_id = job.file_id

    try:
        if pipeline is None:
            processed = await process_file_pipeline(
                file_id,
                session_maker=session_maker,
            )
        else:
            processed = await pipeline(file_id)
    except Exception as error:
        async with transactional_session(session_maker) as session:
            await processing_job_repository.mark_file_processing_job_failed(
                session,
                claimed_job_id,
                job_failure_detail(error),
            )
        raise

    if processed:
        async with transactional_session(session_maker) as session:
            await processing_job_repository.mark_file_processing_job_succeeded(
                session,
                claimed_job_id,
            )
    else:
        async with transactional_session(session_maker) as session:
            await processing_job_repository.mark_file_processing_job_failed(
                session,
                claimed_job_id,
                "file record not found",
            )


async def drain_pending_file_processing_jobs(
    *,
    session_maker=default_session_maker,
    limit: int = 10,
    job_processor: Callable[[int], Awaitable[None]] | None = None,
) -> int:
    async with readonly_session(session_maker) as session:
        job_ids = await processing_job_repository.list_runnable_file_processing_job_ids(
            session,
            limit=limit,
        )
    for job_id in job_ids:
        if job_processor is None:
            await process_file_processing_job(job_id, session_maker=session_maker)
        else:
            await job_processor(job_id)
    return len(job_ids)
