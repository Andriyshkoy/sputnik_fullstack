from sqlalchemy import select
from src.models import ProcessingJob, StoredFile


async def list_files(
    session,
    *,
    limit: int | None = None,
    offset: int = 0,
) -> list[StoredFile]:
    statement = select(StoredFile).order_by(StoredFile.created_at.desc())
    if limit is not None:
        statement = statement.limit(limit)
    if offset:
        statement = statement.offset(offset)

    result = await session.execute(statement)
    return list(result.scalars().all())


async def get_file(session, file_id: str) -> StoredFile | None:
    return await session.get(StoredFile, file_id)


async def create_file(
    session,
    file_item: StoredFile,
    processing_job: ProcessingJob | None = None,
) -> StoredFile:
    session.add(file_item)
    if processing_job is not None:
        session.add(processing_job)
    return file_item


async def update_file_title(
    session,
    file_id: str,
    title: str,
) -> StoredFile | None:
    file_item = await session.get(StoredFile, file_id)
    if not file_item:
        return None

    file_item.title = title
    return file_item


async def delete_file(
    session,
    file_id: str,
) -> StoredFile | None:
    file_item = await session.get(StoredFile, file_id)
    if not file_item:
        return None

    await session.delete(file_item)
    return file_item
