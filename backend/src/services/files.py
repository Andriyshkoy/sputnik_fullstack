import logging
from collections.abc import Callable
from contextlib import suppress
from pathlib import Path
from typing import Protocol
from uuid import uuid4

from src.core.db import async_session_maker as default_session_maker
from src.core.settings import STORAGE_DIR, get_settings
from src.domain.errors import (
    EmptyFileError,
    FileRecordNotFoundError,
    PayloadTooLargeError,
)
from src.domain.files import normalize_file_title
from src.domain.pagination import validate_pagination
from src.models import Alert, StoredFile
from src.repositories import alerts as alert_repository
from src.repositories import files as file_repository
from src.repositories import processing_jobs as processing_job_repository
from src.storage.files import FileStorage, sniff_mime_type
from src.workers import dispatcher as job_dispatcher

from .uow import readonly_session, transactional_session

UPLOAD_CHUNK_SIZE = 1024 * 1024
logger = logging.getLogger(__name__)


class UploadLike(Protocol):
    filename: str | None
    content_type: str | None

    async def read(self, size: int = -1) -> bytes: ...


def _new_file_id() -> str:
    return str(uuid4())


def _default_storage() -> FileStorage:
    return FileStorage(STORAGE_DIR)


async def list_files(
    *,
    limit: int | None = None,
    offset: int = 0,
    session_maker=default_session_maker,
) -> list[StoredFile]:
    pagination_settings = get_settings().pagination
    limit, offset = validate_pagination(
        limit,
        offset,
        default_limit=pagination_settings.default_limit,
        max_limit=pagination_settings.max_limit,
    )
    async with readonly_session(session_maker) as session:
        return await file_repository.list_files(session, limit=limit, offset=offset)


async def list_alerts(
    *,
    limit: int | None = None,
    offset: int = 0,
    session_maker=default_session_maker,
) -> list[Alert]:
    pagination_settings = get_settings().pagination
    limit, offset = validate_pagination(
        limit,
        offset,
        default_limit=pagination_settings.default_limit,
        max_limit=pagination_settings.max_limit,
    )
    async with readonly_session(session_maker) as session:
        return await alert_repository.list_alerts(session, limit=limit, offset=offset)


async def get_file(file_id: str, *, session_maker=default_session_maker) -> StoredFile:
    async with readonly_session(session_maker) as session:
        file_item = await file_repository.get_file(session, file_id)
    if not file_item:
        raise FileRecordNotFoundError()
    return file_item


async def create_file(
    title: str,
    upload_file: UploadLike,
    *,
    session_maker=default_session_maker,
    storage: FileStorage | None = None,
    file_id_factory: Callable[[], str] = _new_file_id,
) -> StoredFile:
    title = normalize_file_title(title)
    file_id = file_id_factory()
    file_storage = storage or _default_storage()
    max_upload_bytes = get_settings().upload_max_bytes
    upload = file_storage.prepare_upload(
        file_id=file_id,
        original_name=upload_file.filename,
        content_type=upload_file.content_type,
    )

    size = 0
    sniff_sample = b""
    with file_storage.open_atomic_writer(upload.stored_name) as temp_file:
        while True:
            chunk = await upload_file.read(UPLOAD_CHUNK_SIZE)
            if not chunk:
                break

            if not sniff_sample:
                sniff_sample = chunk

            next_size = size + len(chunk)
            if next_size > max_upload_bytes:
                raise PayloadTooLargeError()

            temp_file.write(chunk)
            size = next_size

        if size == 0:
            raise EmptyFileError()

    mime_type = sniff_mime_type(
        sniff_sample,
        original_name=upload.original_name,
        content_type=upload_file.content_type,
    )
    file_item = StoredFile(
        id=file_id,
        title=title,
        original_name=upload.original_name,
        stored_name=upload.stored_name,
        mime_type=mime_type,
        size=size,
        processing_status="uploaded",
    )
    processing_job = processing_job_repository.new_file_processing_job(file_id=file_id)

    def cleanup_stored_file() -> None:
        with suppress(Exception):
            file_storage.delete(upload.stored_name)

    try:
        async with transactional_session(session_maker) as session:
            created_file = await file_repository.create_file(
                session,
                file_item,
                processing_job=processing_job,
            )
            flush = getattr(session, "flush", None)
            if flush is not None:
                await flush()

            refresh = getattr(session, "refresh", None)
            if refresh is not None:
                await refresh(file_item)
                await refresh(processing_job)
    except Exception:
        cleanup_stored_file()
        raise

    if processing_job.id is not None:
        try:
            job_dispatcher.publish_file_processing_job(processing_job.id)
        except Exception:
            logger.warning(
                "Failed to publish file processing job %s; durable job remains pending",
                processing_job.id,
                exc_info=True,
            )

    return created_file


async def update_file(
    file_id: str,
    title: str,
    *,
    session_maker=default_session_maker,
) -> StoredFile:
    title = normalize_file_title(title)
    async with transactional_session(session_maker) as session:
        file_item = await file_repository.update_file_title(session, file_id, title)
        if not file_item:
            raise FileRecordNotFoundError()

        flush = getattr(session, "flush", None)
        if flush is not None:
            await flush()

        refresh = getattr(session, "refresh", None)
        if refresh is not None:
            await refresh(file_item)
    return file_item


async def delete_file(
    file_id: str,
    *,
    session_maker=default_session_maker,
    storage: FileStorage | None = None,
) -> None:
    file_storage = storage or _default_storage()
    async with transactional_session(session_maker) as session:
        deleted_file = await file_repository.delete_file(
            session,
            file_id,
        )
        if not deleted_file:
            raise FileRecordNotFoundError()
        stored_name = deleted_file.stored_name

    try:
        file_storage.delete(stored_name)
    except Exception:
        logger.warning(
            "Failed to delete stored file %s after database deletion",
            stored_name,
            exc_info=True,
        )


async def get_file_path(
    file_id: str,
    *,
    session_maker=default_session_maker,
    storage: FileStorage | None = None,
) -> tuple[StoredFile, Path]:
    file_item = await get_file(file_id, session_maker=session_maker)
    stored_path = (storage or _default_storage()).require_path(file_item.stored_name)
    return file_item, stored_path


async def create_alert(
    file_id: str,
    level: str,
    message: str,
    *,
    session_maker=default_session_maker,
) -> Alert:
    async with transactional_session(session_maker) as session:
        alert = await alert_repository.create_alert(
            session,
            file_id=file_id,
            level=level,
            message=message,
        )
        refresh = getattr(session, "refresh", None)
        if refresh is not None:
            await refresh(alert)
        return alert
