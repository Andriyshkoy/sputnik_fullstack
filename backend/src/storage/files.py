import mimetypes
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO, cast

from src.core.settings import STORAGE_DIR
from src.domain.errors import StoredFileNotFoundError

MIME_SNIFF_BYTES = 512


@dataclass(frozen=True)
class StoredUpload:
    original_name: str
    stored_name: str
    mime_type: str


def _fallback_mime_type(name: str, content_type: str | None) -> str:
    return content_type or mimetypes.guess_type(name)[0] or "application/octet-stream"


def _looks_like_utf8_text(sample: bytes) -> bool:
    if not sample or b"\x00" in sample:
        return False
    try:
        sample.decode("utf-8")
    except UnicodeDecodeError:
        return False
    return True


def sniff_mime_type(
    sample: bytes,
    *,
    original_name: str | None,
    content_type: str | None,
) -> str:
    name = original_name or ""
    head = sample[:MIME_SNIFF_BYTES].lstrip()
    raw_head = sample[:MIME_SNIFF_BYTES]

    if raw_head.startswith(b"%PDF"):
        return "application/pdf"
    if raw_head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if raw_head.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if raw_head.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    if raw_head.startswith(b"PK\x03\x04"):
        return "application/zip"
    if head.startswith((b"{", b"[")) and _looks_like_utf8_text(raw_head):
        return "application/json"
    if _looks_like_utf8_text(raw_head):
        return "text/plain"

    return _fallback_mime_type(name, content_type)


class FileStorage:
    def __init__(self, storage_dir: Path = STORAGE_DIR) -> None:
        self.storage_dir = storage_dir

    def prepare_upload(
        self,
        *,
        file_id: str,
        original_name: str | None,
        content_type: str | None,
    ) -> StoredUpload:
        suffix = Path(original_name or "").suffix
        stored_name = f"{file_id}{suffix}"
        return StoredUpload(
            original_name=original_name or stored_name,
            stored_name=stored_name,
            mime_type=_fallback_mime_type(stored_name, content_type),
        )

    def save(self, stored_name: str, content: bytes) -> Path:
        with self.open_atomic_writer(stored_name) as temp_file:
            temp_file.write(content)

        return self.path_for(stored_name)

    @contextmanager
    def open_atomic_writer(self, stored_name: str) -> Iterator[BinaryIO]:
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        stored_path = self.path_for(stored_name)

        temp_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                dir=self.storage_dir,
                prefix=f".{stored_path.name}.",
                suffix=".tmp",
                delete=False,
            ) as temp_file:
                temp_path = Path(temp_file.name)
                yield cast(BinaryIO, temp_file)
                temp_file.flush()

            temp_path.replace(stored_path)
        except Exception:
            if temp_path is not None:
                temp_path.unlink(missing_ok=True)
            raise

    def path_for(self, stored_name: str) -> Path:
        try:
            stored_path = (self.storage_dir / stored_name).resolve(strict=False)
            storage_dir = self.storage_dir.resolve(strict=False)
            stored_path.relative_to(storage_dir)
        except OSError, RuntimeError, ValueError:
            raise StoredFileNotFoundError() from None

        return stored_path

    def require_path(self, stored_name: str) -> Path:
        stored_path = self.path_for(stored_name)
        if not stored_path.exists():
            raise StoredFileNotFoundError()
        return stored_path

    def delete(self, stored_name: str) -> None:
        stored_path = self.path_for(stored_name)
        if stored_path.exists():
            stored_path.unlink()
