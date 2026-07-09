from fastapi import HTTPException
from src.domain.errors import (
    DomainError,
    EmptyFileError,
    FileRecordNotFoundError,
    InvalidPaginationError,
    InvalidTitleError,
    PayloadTooLargeError,
    StoredFileNotFoundError,
)
from starlette import status


def to_http_exception(error: DomainError) -> HTTPException:
    if isinstance(error, PayloadTooLargeError):
        status_code = status.HTTP_413_CONTENT_TOO_LARGE
    elif isinstance(error, EmptyFileError):
        status_code = status.HTTP_400_BAD_REQUEST
    elif isinstance(error, (InvalidPaginationError, InvalidTitleError)):
        status_code = status.HTTP_422_UNPROCESSABLE_CONTENT
    elif isinstance(error, (FileRecordNotFoundError, StoredFileNotFoundError)):
        status_code = status.HTTP_404_NOT_FOUND
    else:
        status_code = status.HTTP_500_INTERNAL_SERVER_ERROR

    return HTTPException(status_code=status_code, detail=error.detail)


def raise_http_exception(error: DomainError) -> None:
    raise to_http_exception(error) from error
