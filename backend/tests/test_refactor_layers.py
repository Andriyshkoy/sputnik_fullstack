import ast
import asyncio
import importlib
import os
import sys
from pathlib import Path

import pytest

BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT))

os.environ.setdefault("POSTGRES_USER", "test")
os.environ.setdefault("POSTGRES_PASSWORD", "test")
os.environ.setdefault("POSTGRES_HOST", "localhost")
os.environ.setdefault("PGPORT", "5432")
os.environ.setdefault("POSTGRES_DB", "test")

from src.core.settings import (  # noqa: E402
    DEFAULT_PAGINATION_LIMIT,
    DEFAULT_PAGINATION_MAX_LIMIT,
)
from src.domain.errors import (  # noqa: E402
    EmptyFileError,
    FileRecordNotFoundError,
    InvalidPaginationError,
    InvalidTitleError,
    StoredFileNotFoundError,
)
from src.domain.processing_jobs import (  # noqa: E402
    FILE_PROCESSING_JOB_TYPE,
    PROCESSING_JOB_PENDING,
)
from src.models import ProcessingJob, StoredFile  # noqa: E402
from src.storage.files import FileStorage  # noqa: E402

file_service = importlib.import_module("src.services.files")


class EmptyUpload:
    filename = "empty.txt"
    content_type = "text/plain"

    async def read(self, size=-1):
        return b""


class BytesUpload:
    def __init__(
        self,
        content: bytes = b"sample",
        *,
        filename: str | None = "sample.txt",
        content_type: str | None = "text/plain",
    ) -> None:
        self.content = content
        self.filename = filename
        self.content_type = content_type
        self.offset = 0

    async def read(self, size=-1):
        if self.offset >= len(self.content):
            return b""

        if size is None or size < 0:
            end = len(self.content)
        else:
            end = min(len(self.content), self.offset + size)

        chunk = self.content[self.offset : end]
        self.offset = end
        return chunk


def test_storage_prepares_and_saves_upload_without_callers_building_paths(tmp_path):
    storage = FileStorage(tmp_path / "files")

    upload = storage.prepare_upload(
        file_id="file-id",
        original_name="report.pdf",
        content_type=None,
    )
    stored_path = storage.save(upload.stored_name, b"%PDF")

    assert upload.original_name == "report.pdf"
    assert upload.stored_name == "file-id.pdf"
    assert upload.mime_type == "application/pdf"
    assert stored_path == tmp_path / "files" / "file-id.pdf"
    assert stored_path.read_bytes() == b"%PDF"


def test_storage_save_cleans_temp_file_when_atomic_replace_fails(tmp_path):
    storage = FileStorage(tmp_path / "files")
    storage.storage_dir.mkdir()
    blocking_path = storage.storage_dir / "blocked.txt"
    blocking_path.mkdir()

    with pytest.raises(OSError):
        storage.save("blocked.txt", b"payload")

    assert blocking_path.is_dir()
    assert list(storage.storage_dir.glob(".blocked.txt.*.tmp")) == []


def test_create_file_streams_upload_chunks_and_records_computed_size(
    monkeypatch, tmp_path
):
    class ChunkedUpload:
        filename = "sample.txt"
        content_type = "text/plain"

        def __init__(self):
            self.chunks = [b"ab", b"cd", b"ef", b""]
            self.read_sizes = []

        async def read(self, size):
            self.read_sizes.append(size)
            return self.chunks.pop(0)

    class SuccessSession:
        def __init__(self):
            self.added = []

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        def add(self, item):
            if isinstance(item, ProcessingJob):
                item.id = 42
            self.added.append(item)

        async def commit(self):
            pass

        async def refresh(self, item):
            pass

    storage = FileStorage(tmp_path / "files")
    session = SuccessSession()
    upload = ChunkedUpload()
    dispatch_calls = []
    monkeypatch.setattr(file_service, "UPLOAD_CHUNK_SIZE", 2)
    monkeypatch.setattr(
        file_service.job_dispatcher,
        "publish_file_processing_job",
        lambda job_id: dispatch_calls.append(job_id),
    )

    file_item = asyncio.run(
        file_service.create_file(
            "  Sample  ",
            upload,
            session_maker=lambda: session,
            storage=storage,
            file_id_factory=lambda: "chunked-id",
        )
    )

    assert file_item.title == "Sample"
    assert upload.read_sizes == [2, 2, 2, 2]
    assert file_item.size == 6
    assert (storage.storage_dir / "chunked-id.txt").read_bytes() == b"abcdef"
    assert [type(item) for item in session.added] == [StoredFile, ProcessingJob]
    processing_job = session.added[1]
    assert processing_job.file_id == "chunked-id"
    assert processing_job.job_type == FILE_PROCESSING_JOB_TYPE
    assert processing_job.status == PROCESSING_JOB_PENDING
    assert dispatch_calls == [42]


def test_create_file_enforces_streaming_upload_cap_and_cleans_temp(
    monkeypatch,
    tmp_path,
):
    storage = FileStorage(tmp_path / "files")

    monkeypatch.setenv("UPLOAD_MAX_BYTES", "5")
    monkeypatch.setenv("UPLOAD_MAX_REQUEST_BYTES", "1000")
    from src.core import settings as settings_module

    settings_module.get_settings.cache_clear()

    async def fail_create_file(*args, **kwargs):
        pytest.fail("database should not be touched when upload exceeds cap")

    monkeypatch.setattr(file_service.file_repository, "create_file", fail_create_file)
    monkeypatch.setattr(
        file_service.job_dispatcher,
        "publish_file_processing_job",
        lambda job_id: pytest.fail(
            "job should not be published when upload exceeds cap"
        ),
    )

    with pytest.raises(file_service.PayloadTooLargeError):
        asyncio.run(
            file_service.create_file(
                "Too large",
                BytesUpload(b"123456", filename="large.txt", content_type="text/plain"),
                session_maker=lambda: pytest.fail("database should not be opened"),
                storage=storage,
                file_id_factory=lambda: "large-id",
            )
        )

    assert list(storage.storage_dir.iterdir()) == []
    settings_module.get_settings.cache_clear()


def test_create_file_uses_server_side_mime_sniff_before_client_fallback(
    monkeypatch,
    tmp_path,
):
    class SuccessSession:
        def __init__(self):
            self.added = []

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        def add(self, item):
            if isinstance(item, ProcessingJob):
                item.id = 43
            self.added.append(item)

        async def commit(self):
            pass

        async def refresh(self, item):
            pass

    storage = FileStorage(tmp_path / "files")
    session = SuccessSession()
    monkeypatch.setattr(
        file_service.job_dispatcher,
        "publish_file_processing_job",
        lambda job_id: None,
    )

    file_item = asyncio.run(
        file_service.create_file(
            "Report",
            BytesUpload(
                b"%PDF-1.7\nbody",
                filename="report.bin",
                content_type="text/plain",
            ),
            session_maker=lambda: session,
            storage=storage,
            file_id_factory=lambda: "sniffed-id",
        )
    )

    assert file_item.mime_type == "application/pdf"
    assert session.added[0].mime_type == "application/pdf"


def test_create_file_keeps_durable_job_when_publish_fails(monkeypatch, tmp_path):
    class SuccessSession:
        def __init__(self):
            self.added = []
            self.committed = False

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        def add(self, item):
            if isinstance(item, ProcessingJob):
                item.id = 99
            self.added.append(item)

        async def commit(self):
            self.committed = True

        async def refresh(self, item):
            pass

    def fail_publish(job_id):
        raise ConnectionError(f"broker unavailable for {job_id}")

    storage = FileStorage(tmp_path / "files")
    session = SuccessSession()
    monkeypatch.setattr(
        file_service.job_dispatcher, "publish_file_processing_job", fail_publish
    )

    file_item = asyncio.run(
        file_service.create_file(
            "Sample",
            BytesUpload(b"payload"),
            session_maker=lambda: session,
            storage=storage,
            file_id_factory=lambda: "durable-id",
        )
    )

    assert file_item.id == "durable-id"
    assert session.committed is True
    assert isinstance(session.added[1], ProcessingJob)
    assert session.added[1].file_id == "durable-id"


def test_create_file_rejects_blank_title_before_stream_or_database(tmp_path):
    class UnreadUpload:
        filename = "sample.txt"
        content_type = "text/plain"

        async def read(self, size=-1):
            pytest.fail("upload stream should not be read for invalid title")

    storage = FileStorage(tmp_path / "files")

    with pytest.raises(InvalidTitleError):
        asyncio.run(
            file_service.create_file(
                "   ",
                UnreadUpload(),
                session_maker=lambda: pytest.fail(
                    "database should not be touched for invalid title"
                ),
                storage=storage,
                file_id_factory=lambda: "invalid-title-id",
            )
        )

    assert not storage.storage_dir.exists()


def test_create_file_rejects_empty_stream_and_cleans_temp_file(tmp_path):
    storage = FileStorage(tmp_path / "files")

    with pytest.raises(EmptyFileError):
        asyncio.run(
            file_service.create_file(
                "Empty",
                EmptyUpload(),
                session_maker=lambda: pytest.fail(
                    "database should not be touched for empty upload"
                ),
                storage=storage,
                file_id_factory=lambda: "empty-id",
            )
        )

    assert list(storage.storage_dir.iterdir()) == []


def test_create_file_cleans_temp_file_when_stream_read_fails(tmp_path):
    class BrokenUpload:
        filename = "broken.txt"
        content_type = "text/plain"

        def __init__(self):
            self.calls = 0

        async def read(self, size):
            self.calls += 1
            if self.calls == 1:
                return b"partial"
            raise RuntimeError("stream failed")

    storage = FileStorage(tmp_path / "files")

    with pytest.raises(RuntimeError, match="stream failed"):
        asyncio.run(
            file_service.create_file(
                "Broken",
                BrokenUpload(),
                session_maker=lambda: pytest.fail(
                    "database should not be touched for failed upload"
                ),
                storage=storage,
                file_id_factory=lambda: "broken-id",
            )
        )

    assert list(storage.storage_dir.iterdir()) == []


def test_storage_requires_existing_file(tmp_path):
    storage = FileStorage(tmp_path)

    with pytest.raises(StoredFileNotFoundError) as exc:
        storage.require_path("missing.txt")

    assert exc.value.detail == "Stored file not found"


@pytest.mark.parametrize("method_name", ["path_for", "require_path", "delete"])
def test_storage_rejects_paths_outside_storage_dir(tmp_path, method_name):
    storage = FileStorage(tmp_path / "files")
    outside_path = tmp_path / "outside.txt"
    outside_path.write_text("keep", encoding="utf-8")

    with pytest.raises(StoredFileNotFoundError):
        getattr(storage, method_name)("../outside.txt")

    assert outside_path.read_text(encoding="utf-8") == "keep"


def test_file_service_rejects_empty_upload_with_domain_error(tmp_path):
    with pytest.raises(EmptyFileError):
        asyncio.run(
            file_service.create_file(
                "Empty",
                EmptyUpload(),
                session_maker=lambda: None,
                storage=FileStorage(tmp_path / "files"),
            )
        )


def test_file_service_rejects_invalid_title_with_domain_error(tmp_path):
    with pytest.raises(InvalidTitleError):
        asyncio.run(
            file_service.create_file(
                "   ",
                EmptyUpload(),
                session_maker=lambda: None,
                storage=FileStorage(tmp_path / "files"),
            )
        )


def test_create_file_removes_final_file_when_db_commit_fails(tmp_path):
    class CommitFailureSession:
        def __init__(self):
            self.rollback_called = False

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        def add(self, item):
            self.item = item

        async def commit(self):
            raise RuntimeError("db commit failed")

        async def rollback(self):
            self.rollback_called = True

        async def refresh(self, item):
            pass

    storage = FileStorage(tmp_path / "files")

    with pytest.raises(RuntimeError, match="db commit failed"):
        asyncio.run(
            file_service.create_file(
                "Sample",
                BytesUpload(b"payload"),
                session_maker=lambda: CommitFailureSession(),
                storage=storage,
                file_id_factory=lambda: "failed-id",
            )
        )

    assert not (storage.storage_dir / "failed-id.txt").exists()
    assert list(storage.storage_dir.glob(".failed-id.txt.*.tmp")) == []


def test_update_file_normalizes_title_before_database_write():
    file_item = StoredFile(
        id="file-id",
        title="Old",
        original_name="sample.txt",
        stored_name="file-id.txt",
        mime_type="text/plain",
        size=7,
        processing_status="uploaded",
    )

    class UpdateSession:
        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def get(self, model, item_id):
            if model is StoredFile and item_id == file_item.id:
                return file_item
            return None

        async def commit(self):
            pass

        async def refresh(self, item):
            pass

    updated_file = asyncio.run(
        file_service.update_file(
            file_item.id,
            "  New title  ",
            session_maker=lambda: UpdateSession(),
        )
    )

    assert updated_file.title == "New title"


def test_update_file_rejects_blank_title_before_database_lookup():
    with pytest.raises(InvalidTitleError):
        asyncio.run(
            file_service.update_file(
                "file-id",
                "   ",
                session_maker=lambda: pytest.fail(
                    "database should not be touched for invalid title"
                ),
            )
        )


@pytest.mark.parametrize(
    ("limit", "offset"),
    [
        (0, 0),
        (DEFAULT_PAGINATION_MAX_LIMIT + 1, 0),
        (None, -1),
    ],
)
def test_list_files_rejects_invalid_pagination_before_repository(
    monkeypatch, limit, offset
):
    async def fail_list_files(*args, **kwargs):
        pytest.fail("repository should not be touched for invalid pagination")

    monkeypatch.setattr(file_service.file_repository, "list_files", fail_list_files)

    with pytest.raises(InvalidPaginationError):
        asyncio.run(file_service.list_files(limit=limit, offset=offset))


def test_list_services_apply_default_limit_and_pass_pagination(monkeypatch):
    file_calls = []
    alert_calls = []

    class ListSession:
        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def rollback(self):
            pytest.fail("readonly session should not rollback on successful list")

    async def fake_list_files(session, *, limit=None, offset=0):
        file_calls.append((session, limit, offset))
        return []

    async def fake_list_alerts(session, *, limit=None, offset=0):
        alert_calls.append((session, limit, offset))
        return []

    session = ListSession()

    def session_maker():
        return session

    monkeypatch.setattr(file_service.file_repository, "list_files", fake_list_files)
    monkeypatch.setattr(file_service.alert_repository, "list_alerts", fake_list_alerts)

    asyncio.run(file_service.list_files(session_maker=session_maker))
    asyncio.run(
        file_service.list_files(limit=10, offset=5, session_maker=session_maker)
    )
    asyncio.run(file_service.list_alerts(session_maker=session_maker))
    asyncio.run(
        file_service.list_alerts(limit=20, offset=3, session_maker=session_maker)
    )

    assert file_calls == [
        (session, DEFAULT_PAGINATION_LIMIT, 0),
        (session, 10, 5),
    ]
    assert alert_calls == [
        (session, DEFAULT_PAGINATION_LIMIT, 0),
        (session, 20, 3),
    ]


def test_file_application_service_does_not_import_api_layer():
    source = (BACKEND_ROOT / "src" / "services" / "files.py").read_text(
        encoding="utf-8"
    )
    module = ast.parse(source)

    imported_modules = {
        alias.name
        for node in ast.walk(module)
        if isinstance(node, ast.Import)
        for alias in node.names
    }
    imported_modules.update(
        node.module
        for node in ast.walk(module)
        if isinstance(node, ast.ImportFrom) and node.module is not None
    )

    assert not any(
        module_name == "src.api" or module_name.startswith("src.api.")
        for module_name in imported_modules
    )


def test_delete_file_keeps_database_delete_when_storage_delete_fails(tmp_path):
    file_item = StoredFile(
        id="file-id",
        title="Sample",
        original_name="sample.txt",
        stored_name="file-id.txt",
        mime_type="text/plain",
        size=7,
        processing_status="uploaded",
    )

    class DeleteSession:
        def __init__(self):
            self.files = {file_item.id: file_item}
            self.pending_delete = None
            self.committed = False

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def get(self, model, item_id):
            if model is StoredFile:
                return self.files.get(item_id)
            return None

        async def delete(self, item):
            self.pending_delete = item

        async def commit(self):
            self.committed = True
            self.files.pop(self.pending_delete.id, None)

    class DeleteFailureStorage(FileStorage):
        def delete(self, stored_name: str) -> None:
            self.deleted_name = stored_name
            raise OSError("unlink failed")

    session = DeleteSession()
    storage = DeleteFailureStorage(tmp_path / "files")
    storage.save(file_item.stored_name, b"payload")

    asyncio.run(
        file_service.delete_file(
            file_item.id,
            session_maker=lambda: session,
            storage=storage,
        )
    )

    assert storage.deleted_name == file_item.stored_name
    assert session.pending_delete is file_item
    assert session.committed is True
    assert file_item.id not in session.files


def test_delete_file_keeps_physical_file_when_db_delete_fails(tmp_path):
    file_item = StoredFile(
        id="file-id",
        title="Sample",
        original_name="sample.txt",
        stored_name="file-id.txt",
        mime_type="text/plain",
        size=7,
        processing_status="uploaded",
    )

    class DeleteFailureSession:
        def __init__(self):
            self.rollback_called = False

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def get(self, model, item_id):
            if model is StoredFile and item_id == file_item.id:
                return file_item
            return None

        async def delete(self, item):
            raise RuntimeError("db delete failed")

        async def commit(self):
            pytest.fail("commit should not run when delete fails")

        async def rollback(self):
            self.rollback_called = True

    storage = FileStorage(tmp_path / "files")
    stored_path = storage.save(file_item.stored_name, b"payload")

    with pytest.raises(RuntimeError, match="db delete failed"):
        asyncio.run(
            file_service.delete_file(
                file_item.id,
                session_maker=lambda: DeleteFailureSession(),
                storage=storage,
            )
        )

    assert stored_path.read_bytes() == b"payload"


def test_delete_file_keeps_physical_file_when_db_commit_fails(tmp_path):
    file_item = StoredFile(
        id="file-id",
        title="Sample",
        original_name="sample.txt",
        stored_name="file-id.txt",
        mime_type="text/plain",
        size=7,
        processing_status="uploaded",
    )

    class CommitFailureSession:
        def __init__(self):
            self.rollback_called = False

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def get(self, model, item_id):
            if model is StoredFile and item_id == file_item.id:
                return file_item
            return None

        async def delete(self, item):
            self.deleted_item = item

        async def commit(self):
            raise RuntimeError("db commit failed")

        async def rollback(self):
            self.rollback_called = True

    storage = FileStorage(tmp_path / "files")
    stored_path = storage.save(file_item.stored_name, b"payload")

    with pytest.raises(RuntimeError, match="db commit failed"):
        asyncio.run(
            file_service.delete_file(
                file_item.id,
                session_maker=lambda: CommitFailureSession(),
                storage=storage,
            )
        )

    assert stored_path.read_bytes() == b"payload"


def test_api_maps_file_not_found_to_404():
    from src.api.errors import to_http_exception

    exc = to_http_exception(FileRecordNotFoundError())

    assert exc.status_code == 404
    assert exc.detail == "File not found"


def test_api_maps_empty_upload_to_400():
    from src.api.errors import to_http_exception

    exc = to_http_exception(EmptyFileError())

    assert exc.status_code == 400
    assert exc.detail == "File is empty"


@pytest.mark.parametrize(
    "error",
    [
        InvalidTitleError(),
        InvalidPaginationError(),
    ],
)
def test_api_maps_validation_domain_errors_to_422(error):
    from src.api.errors import to_http_exception

    exc = to_http_exception(error)

    assert exc.status_code == 422
