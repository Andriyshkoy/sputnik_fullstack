import asyncio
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

from src.core.settings import REDIS_URL  # noqa: E402
from src.domain.processing_jobs import terminal_alert_dedupe_key  # noqa: E402
from src.models import Alert, StoredFile  # noqa: E402
from src.services import file_metadata_io as metadata_io  # noqa: E402
from src.services import file_processing as processing_service  # noqa: E402
from src.workers import tasks  # noqa: E402

_SCAN_STAGE = getattr(processing_service, "scan_" + "file_for_threats")
_METADATA_STAGE = getattr(processing_service, "extract_" + "file_metadata")
_ALERT_STAGE = getattr(processing_service, "send_" + "file_alert")


def test_celery_app_export_keeps_worker_config_and_process_task_names():
    from src.workers.celery_app import (
        FILE_PROCESSING_JOB_TASK,
        PROCESS_PENDING_FILE_PROCESSING_JOBS_TASK,
        TASK_RETRY_KWARGS,
        TRANSIENT_TASK_EXCEPTIONS,
    )
    from src.workers.celery_app import (
        celery_app as worker_celery_app,
    )

    expected_worker_task_names = {
        FILE_PROCESSING_JOB_TASK,
        PROCESS_PENDING_FILE_PROCESSING_JOBS_TASK,
    }

    assert tasks.celery_app is worker_celery_app
    assert tasks.celery_app.conf.broker_url == REDIS_URL
    assert tasks.celery_app.conf.result_backend is None
    assert tasks.celery_app.conf.task_ignore_result is True
    assert tasks.celery_app.conf.task_acks_late is True
    assert tasks.celery_app.conf.task_reject_on_worker_lost is True
    assert FILE_PROCESSING_JOB_TASK == ("src.workers.tasks.process_file_processing_job")
    assert PROCESS_PENDING_FILE_PROCESSING_JOBS_TASK == (
        "src.workers.tasks.process_pending_file_processing_jobs"
    )
    assert tasks.__all__ == [
        "celery_app",
        "process_file_processing_job",
        "process_pending_file_processing_jobs",
    ]
    assert (
        tasks.celery_app.conf.beat_schedule["process-pending-file-processing-jobs"][
            "task"
        ]
        == PROCESS_PENDING_FILE_PROCESSING_JOBS_TASK
    )
    assert {
        task_name
        for task_name in tasks.celery_app.tasks
        if task_name.startswith("src.workers.tasks.")
    } == expected_worker_task_names

    for task in (
        tasks.process_file_processing_job,
        tasks.process_pending_file_processing_jobs,
    ):
        assert task.name in expected_worker_task_names
        assert task.acks_late is True
        assert task.reject_on_worker_lost is True
        assert task.autoretry_for == TRANSIENT_TASK_EXCEPTIONS
        assert task.retry_backoff is True
        assert task.retry_backoff_max == 60
        assert task.retry_jitter is True
        assert task.retry_kwargs == TASK_RETRY_KWARGS

    for legacy_name in (
        "scan_" + "file_for_threats",
        "extract_" + "file_metadata",
        "send_" + "file_alert",
    ):
        assert not hasattr(tasks, legacy_name)
        assert f"src.workers.tasks.{legacy_name}" not in tasks.celery_app.tasks


class FakeSession:
    def __init__(self, files: dict[str, StoredFile]):
        self.files = files
        self.added: list[Alert] = []
        self.commits = 0
        self.rollbacks = 0
        self.active_contexts = 0

    async def __aenter__(self):
        self.active_contexts += 1
        return self

    async def __aexit__(self, exc_type, exc, tb):
        self.active_contexts -= 1
        return False

    async def get(self, model, item_id):
        if model is StoredFile:
            return self.files.get(item_id)
        return None

    def add(self, item):
        self.added.append(item)

    async def commit(self):
        self.commits += 1

    async def rollback(self):
        self.rollbacks += 1


@pytest.fixture
def session_for():
    def build(*file_items: StoredFile) -> FakeSession:
        return FakeSession({file_item.id: file_item for file_item in file_items})

    return build


def session_maker_for(session: FakeSession):
    return lambda: session


def make_file(
    *,
    file_id: str = "file-1",
    original_name: str = "sample.txt",
    stored_name: str = "sample.txt",
    mime_type: str = "text/plain",
    size: int = 12,
    processing_status: str = "uploaded",
    scan_status: str | None = None,
    scan_details: str | None = None,
    requires_attention: bool = False,
) -> StoredFile:
    return StoredFile(
        id=file_id,
        title="Sample",
        original_name=original_name,
        stored_name=stored_name,
        mime_type=mime_type,
        size=size,
        processing_status=processing_status,
        scan_status=scan_status,
        scan_details=scan_details,
        metadata_json=None,
        requires_attention=requires_attention,
    )


@pytest.mark.parametrize(
    ("file_item", "expected_status", "expected_details", "expected_attention"),
    [
        (
            make_file(original_name="run.exe", mime_type="application/octet-stream"),
            "suspicious",
            "suspicious extension .exe",
            True,
        ),
        (
            make_file(original_name="large.txt", size=(10 * 1024 * 1024) + 1),
            "suspicious",
            "file is larger than 10 MB",
            True,
        ),
        (
            make_file(original_name="report.pdf", mime_type="text/plain"),
            "suspicious",
            "pdf extension does not match mime type",
            True,
        ),
        (
            make_file(original_name="notes.txt", mime_type="text/plain"),
            "clean",
            "no threats found",
            False,
        ),
    ],
)
def test_scan_stage_baseline_rules(
    session_for,
    file_item,
    expected_status,
    expected_details,
    expected_attention,
):
    session = session_for(file_item)

    scanned = asyncio.run(
        _SCAN_STAGE(
            file_item.id,
            session_maker=session_maker_for(session),
        )
    )

    assert scanned is True
    assert file_item.processing_status == "processing"
    assert file_item.scan_status == expected_status
    assert file_item.scan_details == expected_details
    assert file_item.requires_attention is expected_attention
    assert session.commits == 1


@pytest.mark.parametrize(
    ("file_item", "content", "expected_metadata"),
    [
        (
            make_file(
                file_id="text-file",
                original_name="notes.txt",
                stored_name="text-file.txt",
                mime_type="text/plain",
                size=len("first\nsecond\n"),
            ),
            "first\nsecond\n",
            {
                "extension": ".txt",
                "size_bytes": len("first\nsecond\n"),
                "mime_type": "text/plain",
                "line_count": 2,
                "char_count": len("first\nsecond\n"),
            },
        ),
        (
            make_file(
                file_id="pdf-file",
                original_name="report.pdf",
                stored_name="pdf-file.pdf",
                mime_type="application/pdf",
                size=23,
            ),
            b"%PDF /Type /Page /Type /Page",
            {
                "extension": ".pdf",
                "size_bytes": 23,
                "mime_type": "application/pdf",
                "approx_page_count": 2,
            },
        ),
        (
            make_file(
                file_id="binary-file",
                original_name="payload.bin",
                stored_name="binary-file.bin",
                mime_type="application/octet-stream",
                size=3,
            ),
            b"\x00\x01\x02",
            {
                "extension": ".bin",
                "size_bytes": 3,
                "mime_type": "application/octet-stream",
            },
        ),
    ],
)
def test_metadata_stage_baseline_by_mime_type(
    tmp_path,
    session_for,
    file_item,
    content,
    expected_metadata,
):
    session = session_for(file_item)

    stored_path = tmp_path / file_item.stored_name
    if isinstance(content, bytes):
        stored_path.write_bytes(content)
    else:
        stored_path.write_text(content, encoding="utf-8")

    extracted = asyncio.run(
        _METADATA_STAGE(
            file_item.id,
            session_maker=session_maker_for(session),
            storage_dir=tmp_path,
            metadata_builder=metadata_io.build_file_metadata,
        )
    )

    assert extracted is True
    assert file_item.metadata_json == expected_metadata
    assert file_item.processing_status == "processed"
    assert session.commits == 1
    assert len(session.added) == 1
    alert = session.added[0]
    assert alert.level == "info"
    assert alert.message == "File processed successfully"
    assert alert.dedupe_key == terminal_alert_dedupe_key(file_item.id)


def test_metadata_stage_builds_snapshot_outside_active_session(
    tmp_path,
    session_for,
):
    file_item = make_file(
        file_id="outside-session",
        original_name="notes.txt",
        stored_name="outside-session.txt",
        mime_type="text/plain",
        size=6,
    )
    stored_path = tmp_path / file_item.stored_name
    stored_path.write_text("sample", encoding="utf-8")
    session = session_for(file_item)
    observed_active_contexts = []
    expected_metadata = {
        "extension": ".txt",
        "size_bytes": file_item.size,
        "mime_type": file_item.mime_type,
        "source": "custom-builder",
    }

    def build_metadata(file_arg, metadata_path):
        observed_active_contexts.append(session.active_contexts)
        assert session.active_contexts == 0
        assert file_arg.id == file_item.id
        assert file_arg.original_name == file_item.original_name
        assert file_arg.stored_name == file_item.stored_name
        assert metadata_path == stored_path
        return expected_metadata

    extracted = asyncio.run(
        _METADATA_STAGE(
            file_item.id,
            session_maker=session_maker_for(session),
            storage_dir=tmp_path,
            metadata_builder=build_metadata,
        )
    )

    assert extracted is True
    assert observed_active_contexts == [0]
    assert file_item.metadata_json == expected_metadata
    assert file_item.processing_status == "processed"
    assert session.commits == 1
    assert len(session.added) == 1
    assert session.added[0].dedupe_key == terminal_alert_dedupe_key(file_item.id)


def test_metadata_io_counts_text_lines_and_chars_without_full_read(
    monkeypatch,
    tmp_path,
):
    content = "café\nsecond\nthird"
    file_item = make_file(
        file_id="streaming-text",
        original_name="notes.txt",
        stored_name="streaming-text.txt",
        mime_type="text/plain",
        size=len(content.encode("utf-8")),
    )

    stored_path = tmp_path / file_item.stored_name
    stored_path.write_text(content, encoding="utf-8")

    def fail_read_text(self, *args, **kwargs):
        raise AssertionError("metadata extraction must not read the full text file")

    monkeypatch.setattr(Path, "read_text", fail_read_text)

    metadata = metadata_io.build_file_metadata(file_item, stored_path, chunk_size=4)

    assert metadata == {
        "extension": ".txt",
        "size_bytes": len(content.encode("utf-8")),
        "mime_type": "text/plain",
        "line_count": len(content.splitlines()),
        "char_count": len(content),
    }


def test_metadata_io_counts_pdf_pages_without_full_read(monkeypatch, tmp_path):
    content = b"%PDF /Type /Page body /Type /Page"
    file_item = make_file(
        file_id="streaming-pdf",
        original_name="report.pdf",
        stored_name="streaming-pdf.pdf",
        mime_type="application/pdf",
        size=len(content),
    )

    stored_path = tmp_path / file_item.stored_name
    stored_path.write_bytes(content)

    def fail_read_bytes(self, *args, **kwargs):
        raise AssertionError("metadata extraction must not read the full pdf file")

    monkeypatch.setattr(Path, "read_bytes", fail_read_bytes)

    metadata = metadata_io.build_file_metadata(file_item, stored_path, chunk_size=5)

    assert metadata == {
        "extension": ".pdf",
        "size_bytes": len(content),
        "mime_type": "application/pdf",
        "approx_page_count": 2,
    }


def test_metadata_stage_marks_failed_and_schedules_alert_on_unexpected_exception(
    tmp_path,
    session_for,
):
    file_item = make_file(
        file_id="broken-metadata",
        original_name="broken.txt",
        stored_name="broken-metadata.txt",
        mime_type="text/plain",
        size=6,
    )

    stored_path = tmp_path / file_item.stored_name
    stored_path.write_text("sample", encoding="utf-8")

    def fail_metadata(_file_item, _path):
        raise RuntimeError("parser failed")

    session = session_for(file_item)

    extracted = asyncio.run(
        _METADATA_STAGE(
            file_item.id,
            session_maker=session_maker_for(session),
            storage_dir=tmp_path,
            metadata_builder=fail_metadata,
        )
    )

    assert extracted is True
    assert file_item.processing_status == "failed"
    assert file_item.scan_status == "failed"
    assert file_item.scan_details == processing_service.PUBLIC_PROCESSING_FAILURE_DETAIL
    assert file_item.metadata_json is None
    assert session.commits == 1
    assert len(session.added) == 1
    assert session.added[0].level == "critical"
    assert session.added[0].message == "File processing failed"
    assert session.added[0].dedupe_key == terminal_alert_dedupe_key(file_item.id)


def test_metadata_stage_rejects_path_traversal_without_reading_outside_file(
    tmp_path,
    session_for,
):
    outside_path = tmp_path / "outside.txt"
    outside_path.write_text("outside secret", encoding="utf-8")
    storage_dir = tmp_path / "files"
    storage_dir.mkdir()
    file_item = make_file(
        file_id="traversal-metadata",
        original_name="outside.txt",
        stored_name="../outside.txt",
        mime_type="text/plain",
        size=outside_path.stat().st_size,
    )

    def fail_metadata(_file_item, metadata_path):
        pytest.fail(f"outside path must not be read: {metadata_path}")

    session = session_for(file_item)

    extracted = asyncio.run(
        _METADATA_STAGE(
            file_item.id,
            session_maker=session_maker_for(session),
            storage_dir=storage_dir,
            metadata_builder=fail_metadata,
        )
    )

    assert extracted is True
    assert outside_path.read_text(encoding="utf-8") == "outside secret"
    assert file_item.processing_status == "failed"
    assert file_item.scan_status == "failed"
    assert file_item.scan_details == processing_service.PUBLIC_PROCESSING_FAILURE_DETAIL
    assert file_item.metadata_json is None
    assert session.commits == 1
    assert len(session.added) == 1
    assert session.added[0].level == "critical"


@pytest.mark.parametrize(
    (
        "file_item",
        "content",
        "expected_scan_status",
        "expected_processing_status",
        "expected_level",
        "expected_message",
    ),
    [
        (
            make_file(file_id="clean-pipeline", stored_name="clean-pipeline.txt"),
            "safe\ncontent",
            "clean",
            "processed",
            "info",
            "File processed successfully",
        ),
        (
            make_file(
                file_id="suspicious-pipeline",
                original_name="deploy.sh",
                stored_name="suspicious-pipeline.sh",
                mime_type="text/plain",
            ),
            "echo deploy",
            "suspicious",
            "processed",
            "warning",
            "File requires attention: suspicious extension .sh",
        ),
        (
            make_file(file_id="failure-pipeline", stored_name="missing.txt"),
            None,
            "clean",
            "failed",
            "critical",
            "File processing failed",
        ),
    ],
)
def test_process_file_pipeline_handles_clean_suspicious_and_failure(
    tmp_path,
    session_for,
    file_item,
    content,
    expected_scan_status,
    expected_processing_status,
    expected_level,
    expected_message,
):
    session = session_for(file_item)
    if content is not None:
        (tmp_path / file_item.stored_name).write_text(content, encoding="utf-8")

    processed = asyncio.run(
        processing_service.process_file_pipeline(
            file_item.id,
            session_maker=session_maker_for(session),
            storage_dir=tmp_path,
            metadata_builder=metadata_io.build_file_metadata,
        )
    )

    assert processed is True
    assert file_item.scan_status == expected_scan_status
    assert file_item.processing_status == expected_processing_status
    assert session.commits == 2
    assert len(session.added) == 1
    alert = session.added[0]
    assert alert.level == expected_level
    assert alert.message == expected_message
    assert alert.dedupe_key == terminal_alert_dedupe_key(file_item.id)


def test_process_file_pipeline_retry_does_not_duplicate_terminal_alert(
    tmp_path,
    session_for,
):
    file_item = make_file(file_id="retry-pipeline", stored_name="retry-pipeline.txt")
    (tmp_path / file_item.stored_name).write_text("safe content", encoding="utf-8")
    session = session_for(file_item)

    asyncio.run(
        processing_service.process_file_pipeline(
            file_item.id,
            session_maker=session_maker_for(session),
            storage_dir=tmp_path,
            metadata_builder=metadata_io.build_file_metadata,
        )
    )
    asyncio.run(
        processing_service.process_file_pipeline(
            file_item.id,
            session_maker=session_maker_for(session),
            storage_dir=tmp_path,
            metadata_builder=metadata_io.build_file_metadata,
        )
    )

    assert file_item.processing_status == "processed"
    assert session.commits == 4
    assert len(session.added) == 1
    assert session.added[0].dedupe_key == terminal_alert_dedupe_key(file_item.id)


@pytest.mark.parametrize(
    ("file_item", "expected_level", "expected_message"),
    [
        (
            make_file(file_id="failed", processing_status="failed"),
            "critical",
            "File processing failed",
        ),
        (
            make_file(
                file_id="warning",
                processing_status="processed",
                scan_details="suspicious extension .sh",
                requires_attention=True,
            ),
            "warning",
            "File requires attention: suspicious extension .sh",
        ),
        (
            make_file(file_id="info", processing_status="processed"),
            "info",
            "File processed successfully",
        ),
    ],
)
def test_terminal_alert_stage_selects_level_from_current_status(
    session_for,
    file_item,
    expected_level,
    expected_message,
):
    session = session_for(file_item)

    sent = asyncio.run(
        _ALERT_STAGE(
            file_item.id,
            session_maker=session_maker_for(session),
        )
    )

    assert sent is True
    assert session.commits == 1
    assert len(session.added) == 1
    alert = session.added[0]
    assert isinstance(alert, Alert)
    assert alert.file_id == file_item.id
    assert alert.level == expected_level
    assert alert.message == expected_message
    assert alert.dedupe_key == terminal_alert_dedupe_key(file_item.id)


def test_terminal_alert_stage_is_idempotent_for_terminal_event_retries(session_for):
    file_item = make_file(file_id="duplicate-alert", processing_status="processed")
    session = session_for(file_item)

    asyncio.run(
        _ALERT_STAGE(
            file_item.id,
            session_maker=session_maker_for(session),
        )
    )
    asyncio.run(
        _ALERT_STAGE(
            file_item.id,
            session_maker=session_maker_for(session),
        )
    )

    assert session.commits == 2
    assert len(session.added) == 1
    alert = session.added[0]
    assert alert.file_id == file_item.id
    assert alert.level == "info"
    assert alert.message == "File processed successfully"
    assert alert.dedupe_key == terminal_alert_dedupe_key(file_item.id)
