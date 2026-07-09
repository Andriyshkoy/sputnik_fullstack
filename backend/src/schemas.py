from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints
from src.domain.files import FILE_TITLE_MAX_LENGTH, FILE_TITLE_MIN_LENGTH

FileTitle = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=FILE_TITLE_MIN_LENGTH,
        max_length=FILE_TITLE_MAX_LENGTH,
    ),
]


class FileItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    original_name: str
    mime_type: str
    size: int
    processing_status: str
    scan_status: str | None
    scan_details: str | None
    metadata_json: dict | None
    requires_attention: bool
    created_at: datetime
    updated_at: datetime


class FileUpdate(BaseModel):
    title: FileTitle


class AlertItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    file_id: str
    level: str
    message: str
    created_at: datetime
