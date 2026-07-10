import asyncio
import importlib
import os
import sys
from pathlib import Path

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT))

os.environ.setdefault("POSTGRES_USER", "test")
os.environ.setdefault("POSTGRES_PASSWORD", "test")
os.environ.setdefault("POSTGRES_HOST", "localhost")
os.environ.setdefault("PGPORT", "5432")
os.environ.setdefault("POSTGRES_DB", "test")

from src.api import router as router_module  # noqa: E402
from src.core.settings import CorsSettings, RedisSettings, StorageSettings  # noqa: E402
from src.domain import file_metadata  # noqa: E402
from src.domain.errors import (  # noqa: E402
    DomainError,
    FileRecordNotFoundError,
)
from src.models import Alert, StoredFile  # noqa: E402
from src.services import files as file_service  # noqa: E402
from src.storage import files as storage_module  # noqa: E402
from src.storage.files import FileStorage, sniff_mime_type  # noqa: E402
from src.transport import http_errors  # noqa: E402

app_module = importlib.import_module("src.app")


class ServiceSession:
    def __init__(self, *, file_item: StoredFile | None = None) -> None:
        self.file_item = file_item
        self.added: list[object] = []
        self.deleted: list[object] = []
        self.commits = 0
        self.rollbacks = 0
        self.flushes = 0
        self.refreshed: list[object] = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    async def get(self, model, item_id):
        if model is StoredFile and self.file_item is not None:
            if item_id == self.file_item.id:
                return self.file_item
        return None

    def add(self, item):
        self.added.append(item)

    async def delete(self, item):
        self.deleted.append(item)

    async def flush(self):
        self.flushes += 1

    async def refresh(self, item):
        self.refreshed.append(item)

    async def commit(self):
        self.commits += 1

    async def rollback(self):
        self.rollbacks += 1


class BytesUpload:
    filename = "sample.txt"
    content_type = "text/plain"

    def __init__(self, content: bytes = b"sample") -> None:
        self.content = content
        self.offset = 0

    async def read(self, size: int = -1) -> bytes:
        if self.offset >= len(self.content):
            return b""
        end = (
            len(self.content)
            if size < 0
            else min(len(self.content), self.offset + size)
        )
        chunk = self.content[self.offset : end]
        self.offset = end
        return chunk


def make_file(
    *,
    file_id: str = "file-1",
    stored_name: str = "file-1.txt",
) -> StoredFile:
    return StoredFile(
        id=file_id,
        title="Sample",
        original_name="sample.txt",
        stored_name=stored_name,
        mime_type="text/plain",
        size=6,
        processing_status="uploaded",
    )


def session_maker_for(session):
    return lambda: session


def test_settings_validator_uncovered_branches():
    with pytest.raises(ValidationError):
        RedisSettings(url="  ")

    with pytest.raises(ValidationError):
        StorageSettings(directory=None)

    with pytest.raises(ValidationError):
        StorageSettings(directory=Path(" "))

    with pytest.raises(ValidationError):
        CorsSettings(allowed_origins=["https://app.example.com", "  "])


def test_file_metadata_counts_crlf_unicode_breaks_and_empty_text():
    empty_counts = file_metadata.TextMetadataCounts()
    assert file_metadata.text_metadata_from_counts(empty_counts) == {
        "line_count": 0,
        "char_count": 0,
    }

    counts = file_metadata.TextMetadataCounts()
    file_metadata.consume_text_metadata("a\r\nb\u2028", counts)

    assert counts.char_count == 5
    assert counts.line_break_count == 2
    assert counts.ended_with_line_break is True
    assert counts.previous_cr is False
    assert file_metadata.text_metadata_from_counts(counts) == {
        "line_count": 2,
        "char_count": 5,
    }


@pytest.mark.parametrize(
    ("sample", "original_name", "content_type", "expected"),
    [
        (b"", "payload.bin", None, "application/octet-stream"),
        (b"\x00text", "payload.txt", "application/custom", "application/custom"),
        (b"\xff", "payload.unknown", None, "application/octet-stream"),
        (b"\x89PNG\r\n\x1a\nrest", "image.bin", None, "image/png"),
        (b"\xff\xd8\xffrest", "image.bin", None, "image/jpeg"),
        (b"GIF89arest", "image.bin", None, "image/gif"),
        (b"PK\x03\x04rest", "archive.bin", None, "application/zip"),
        (b"  {\"ok\": true}", "payload.bin", None, "application/json"),
        (b"plain text", "payload.bin", None, "text/plain"),
    ],
)
def test_sniff_mime_type_magic_text_and_fallback_branches(
    sample,
    original_name,
    content_type,
    expected,
):
    assert (
        sniff_mime_type(
            sample,
            original_name=original_name,
            content_type=content_type,
        )
        == expected
    )


def test_app_upload_content_length_helper_ignores_non_upload_and_invalid_values():
    settings = type("Settings", (), {"upload_max_request_bytes": 10})()

    assert (
        app_module._upload_content_length_exceeds_limit(
            {"method": "GET", "path": "/files", "headers": []},
            settings,
        )
        is False
    )
    assert (
        app_module._upload_content_length_exceeds_limit(
            {
                "method": "POST",
                "path": "/files",
                "headers": [(b"content-length", b"not-a-number")],
            },
            settings,
        )
        is False
    )


def test_upload_receive_guard_passes_non_request_messages():
    async def receive():
        return {"type": "http.disconnect"}

    guard = app_module.UploadReceiveGuard(receive, limit=1)

    assert asyncio.run(guard()) == {"type": "http.disconnect"}
    assert guard.rejected is False


def test_hardening_middleware_delegates_non_http_scope():
    calls = []

    async def inner_app(scope, receive, send):
        calls.append(scope["type"])

    middleware = app_module.HardeningMiddleware(inner_app)

    asyncio.run(
        middleware(
            {"type": "lifespan"},
            lambda: None,
            lambda message: None,
        )
    )

    assert calls == ["lifespan"]


def test_hardening_middleware_swallows_upload_limit_before_response_started(
    monkeypatch,
):
    settings = type(
        "Settings",
        (),
        {
            "api_auth_enabled": False,
            "api_auth_token": None,
            "upload_max_request_bytes": 1,
        },
    )()
    monkeypatch.setattr(app_module, "get_settings", lambda: settings)

    async def inner_app(scope, receive, send):
        raise app_module.UploadBodyTooLargeError()

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    sent: list[dict] = []

    async def send(message):
        sent.append(message)

    middleware = app_module.HardeningMiddleware(inner_app)

    asyncio.run(middleware(_upload_scope(), receive, send))

    assert sent == []


def _upload_scope() -> dict:
    return {
        "type": "http",
        "method": "POST",
        "path": "/files",
        "headers": [],
    }


def test_hardening_middleware_reraises_stream_limit_after_response_started(monkeypatch):
    settings = type(
        "Settings",
        (),
        {
            "api_auth_enabled": False,
            "api_auth_token": None,
            "upload_max_request_bytes": 1,
        },
    )()
    monkeypatch.setattr(app_module, "get_settings", lambda: settings)

    async def inner_app(scope, receive, send):
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await receive()

    async def receive():
        return {"type": "http.request", "body": b"xx", "more_body": False}

    sent = []

    async def send(message):
        sent.append(message)

    middleware = app_module.HardeningMiddleware(inner_app)

    with pytest.raises(app_module.UploadBodyTooLargeError):
        asyncio.run(middleware(_upload_scope(), receive, send))

    assert sent[0]["headers"] == [(b"x-content-type-options", b"nosniff")]


def test_hardening_middleware_raises_if_app_swallows_rejection_after_start(monkeypatch):
    settings = type(
        "Settings",
        (),
        {
            "api_auth_enabled": False,
            "api_auth_token": None,
            "upload_max_request_bytes": 1,
        },
    )()
    monkeypatch.setattr(app_module, "get_settings", lambda: settings)

    async def inner_app(scope, receive, send):
        await send({"type": "http.response.start", "status": 200, "headers": []})
        try:
            await receive()
        except app_module.UploadBodyTooLargeError:
            pass

    async def receive():
        return {"type": "http.request", "body": b"xx", "more_body": False}

    async def send(message):
        pass

    middleware = app_module.HardeningMiddleware(inner_app)

    with pytest.raises(app_module.UploadBodyTooLargeError):
        asyncio.run(middleware(_upload_scope(), receive, send))


def test_router_delete_view_delegates_to_service(monkeypatch):
    calls = []

    async def fake_delete_file(file_id: str):
        calls.append(file_id)

    monkeypatch.setattr(router_module.file_service, "delete_file", fake_delete_file)

    assert asyncio.run(router_module.delete_file_view("file-1")) is None
    assert calls == ["file-1"]


def test_http_error_helpers_cover_generic_domain_error_and_raise_path():
    generic = DomainError("custom failure")

    exception = http_errors.to_http_exception(generic)

    assert exception.status_code == 500
    assert exception.detail == "custom failure"
    with pytest.raises(HTTPException) as exc_info:
        http_errors.raise_http_exception(generic)
    assert exc_info.value.status_code == 500


def test_file_service_get_file_success_and_missing_paths():
    file_item = make_file()
    found_session = ServiceSession(file_item=file_item)
    missing_session = ServiceSession()

    found = asyncio.run(
        file_service.get_file(
            file_item.id,
            session_maker=session_maker_for(found_session),
        )
    )

    assert found is file_item
    with pytest.raises(FileRecordNotFoundError):
        asyncio.run(
            file_service.get_file(
                "missing",
                session_maker=session_maker_for(missing_session),
            )
        )


def test_file_service_create_file_flushes_when_session_supports_flush(
    monkeypatch,
    tmp_path,
):
    session = ServiceSession()
    storage = FileStorage(tmp_path / "files")
    monkeypatch.setattr(
        file_service.job_dispatcher,
        "publish_file_processing_job",
        lambda job_id: pytest.fail("job id should be unavailable before db refresh"),
    )

    file_item = asyncio.run(
        file_service.create_file(
            "Sample",
            BytesUpload(),
            session_maker=session_maker_for(session),
            storage=storage,
            file_id_factory=lambda: "flush-id",
        )
    )

    assert file_item.id == "flush-id"
    assert session.flushes == 1
    assert session.commits == 1
    assert (storage.storage_dir / "flush-id.txt").read_bytes() == b"sample"


def test_file_service_update_flushes_and_raises_when_record_missing():
    file_item = make_file()
    found_session = ServiceSession(file_item=file_item)
    missing_session = ServiceSession()

    updated = asyncio.run(
        file_service.update_file(
            file_item.id,
            "  Updated  ",
            session_maker=session_maker_for(found_session),
        )
    )

    assert updated is file_item
    assert updated.title == "Updated"
    assert found_session.flushes == 1
    assert found_session.refreshed == [file_item]
    with pytest.raises(FileRecordNotFoundError):
        asyncio.run(
            file_service.update_file(
                "missing",
                "Updated",
                session_maker=session_maker_for(missing_session),
            )
        )
    assert missing_session.rollbacks == 1


def test_file_service_delete_raises_when_record_missing():
    session = ServiceSession()

    with pytest.raises(FileRecordNotFoundError):
        asyncio.run(
            file_service.delete_file(
                "missing",
                session_maker=session_maker_for(session),
                storage=FileStorage(Path("/tmp/not-used")),
            )
        )

    assert session.rollbacks == 1


def test_file_service_get_file_path_resolves_storage_path(tmp_path):
    file_item = make_file(stored_name="stored.txt")
    stored_path = tmp_path / "files" / "stored.txt"
    stored_path.parent.mkdir()
    stored_path.write_text("sample", encoding="utf-8")
    session = ServiceSession(file_item=file_item)

    resolved_file, resolved_path = asyncio.run(
        file_service.get_file_path(
            file_item.id,
            session_maker=session_maker_for(session),
            storage=FileStorage(stored_path.parent),
        )
    )

    assert resolved_file is file_item
    assert resolved_path == stored_path


def test_file_service_create_and_update_skip_optional_refreshes(tmp_path):
    class NoRefreshSession:
        def __init__(self) -> None:
            self.added: list[object] = []
            self.file_item: StoredFile | None = None
            self.commits = 0
            self.rollbacks = 0

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        def add(self, item):
            self.added.append(item)
            if isinstance(item, StoredFile):
                self.file_item = item

        async def get(self, model, item_id):
            if model is StoredFile and self.file_item is not None:
                if item_id == self.file_item.id:
                    return self.file_item
            return None

        async def commit(self):
            self.commits += 1

        async def rollback(self):
            self.rollbacks += 1

    session = NoRefreshSession()
    storage = FileStorage(tmp_path / "files")

    file_item = asyncio.run(
        file_service.create_file(
            "No refresh",
            BytesUpload(b"payload"),
            session_maker=session_maker_for(session),
            storage=storage,
            file_id_factory=lambda: "no-refresh",
        )
    )

    updated = asyncio.run(
        file_service.update_file(
            file_item.id,
            "Updated without refresh",
            session_maker=session_maker_for(session),
        )
    )

    assert file_item.id == "no-refresh"
    assert updated is file_item
    assert file_item.title == "Updated without refresh"
    assert session.commits == 2
    assert session.rollbacks == 0


def test_file_service_create_alert_refreshes_when_supported():
    session = ServiceSession()

    alert = asyncio.run(
        file_service.create_alert(
            "file-1",
            "warning",
            "Review file",
            session_maker=session_maker_for(session),
        )
    )

    assert isinstance(alert, Alert)
    assert alert is session.added[0]
    assert session.refreshed == [alert]


def test_file_service_create_alert_skips_optional_refresh():
    class NoRefreshSession:
        def __init__(self) -> None:
            self.added: list[object] = []
            self.commits = 0

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        def add(self, item):
            self.added.append(item)

        async def commit(self):
            self.commits += 1

        async def rollback(self):
            raise AssertionError("rollback should not run")

    session = NoRefreshSession()

    alert = asyncio.run(
        file_service.create_alert(
            "file-1",
            "info",
            "File processed successfully",
            session_maker=session_maker_for(session),
        )
    )

    assert isinstance(alert, Alert)
    assert alert is session.added[0]
    assert session.commits == 1


def test_storage_handles_atomic_writer_setup_failures_and_missing_delete(
    monkeypatch,
    tmp_path,
):
    storage = FileStorage(tmp_path / "files")
    storage.delete("missing.txt")

    def fail_named_temporary_file(*args, **kwargs):
        raise OSError("temporary file unavailable")

    monkeypatch.setattr(
        storage_module.tempfile,
        "NamedTemporaryFile",
        fail_named_temporary_file,
    )

    with pytest.raises(OSError, match="temporary file unavailable"):
        storage.save("file.txt", b"payload")

    assert list(storage.storage_dir.iterdir()) == []
