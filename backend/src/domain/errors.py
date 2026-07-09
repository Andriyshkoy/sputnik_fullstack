class DomainError(Exception):
    default_detail = "Domain error"

    def __init__(self, detail: str | None = None) -> None:
        self.detail = detail or self.default_detail
        super().__init__(self.detail)


class EmptyFileError(DomainError):
    default_detail = "File is empty"


class PayloadTooLargeError(DomainError):
    default_detail = "Uploaded file is too large"


class InvalidTitleError(DomainError):
    default_detail = "Title must be between 1 and 255 characters"


class InvalidPaginationError(DomainError):
    default_detail = "Invalid pagination parameters"


class FileRecordNotFoundError(DomainError):
    default_detail = "File not found"


class StoredFileNotFoundError(DomainError):
    default_detail = "Stored file not found"
