from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from fastapi.responses import FileResponse
from src.api.auth import require_api_auth
from src.api.errors import DomainErrorRoute
from src.core.settings import settings
from src.domain.pagination import PAGINATION_LIMIT_MIN, PAGINATION_OFFSET_MIN
from src.schemas import AlertItem, FileItem, FileTitle, FileUpdate

from ..services import files as file_service

router = APIRouter(
    route_class=DomainErrorRoute,
    dependencies=[Depends(require_api_auth)],
)

LimitQuery = Annotated[
    int,
    Query(ge=PAGINATION_LIMIT_MIN, le=settings.pagination_max_limit),
]
OffsetQuery = Annotated[int, Query(ge=PAGINATION_OFFSET_MIN)]
UploadedFile = Annotated[UploadFile, File(...)]


@router.get("/files", response_model=list[FileItem])
async def list_files_view(
    limit: LimitQuery = settings.pagination_default_limit,
    offset: OffsetQuery = 0,
):
    return await file_service.list_files(limit=limit, offset=offset)


@router.get("/alerts", response_model=list[AlertItem])
async def list_alerts_view(
    limit: LimitQuery = settings.pagination_default_limit,
    offset: OffsetQuery = 0,
):
    return await file_service.list_alerts(limit=limit, offset=offset)


@router.post("/files", response_model=FileItem, status_code=201)
async def create_file_view(
    title: Annotated[FileTitle, Form(...)],
    file: UploadedFile,
):
    return await file_service.create_file(title=title, upload_file=file)


@router.get("/files/{file_id}", response_model=FileItem)
async def get_file_view(file_id: str):
    return await file_service.get_file(file_id)


@router.patch("/files/{file_id}", response_model=FileItem)
async def update_file_view(
    file_id: str,
    payload: FileUpdate,
):
    return await file_service.update_file(file_id=file_id, title=payload.title)


@router.get("/files/{file_id}/download")
async def download_file(file_id: str):
    file_item, stored_path = await file_service.get_file_path(file_id)
    return FileResponse(
        path=stored_path,
        media_type=file_item.mime_type,
        filename=file_item.original_name,
    )


@router.delete("/files/{file_id}", status_code=204)
async def delete_file_view(file_id: str):
    await file_service.delete_file(file_id)
