import asyncio
import importlib
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT))

os.environ.setdefault("POSTGRES_USER", "test")
os.environ.setdefault("POSTGRES_PASSWORD", "test")
os.environ.setdefault("POSTGRES_HOST", "localhost")
os.environ.setdefault("PGPORT", "5432")
os.environ.setdefault("POSTGRES_DB", "test")

from src.models import StoredFile  # noqa: E402
from src.services import file_processing as processing_service  # noqa: E402
from src.workers import dispatcher, tasks  # noqa: E402


class Session:
    def __init__(self, *, file_item: StoredFile | None = None) -> None:
        self.file_item = file_item
        self.added: list[object] = []
        self.commits = 0
        self.rollbacks = 0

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

    async def commit(self):
        self.commits += 1

    async def rollback(self):
        self.rollbacks += 1


def session_maker_for(session):
    return lambda: session


def make_file(
    *,
    file_id: str = "file-1",
    original_name: str = "sample.txt",
    stored_name: str = "sample.txt",
    mime_type: str = "text/plain",
    size: int = 6,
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
        requires_attention=requires_attention,
    )


def test_file_processing_small_helpers_and_missing_file_branches(tmp_path):
    session = Session()
    metadata = {"extension": ".txt", "size_bytes": 6, "mime_type": "text/plain"}

    assert processing_service.metadata_failure_detail() == "file processing failed"
    assert len(processing_service.job_failure_detail(RuntimeError("x" * 1200))) == 1000

    file_item = make_file(processing_status="processed")
    assert processing_service.terminal_alert_payload_for_file(file_item) == (
        "info",
        "File processed successfully",
    )

    assert (
        asyncio.run(
            processing_service.mark_metadata_extraction_failed(
                "missing",
                session_maker=session_maker_for(session),
            )
        )
        is False
    )
    assert (
        asyncio.run(
            processing_service.mark_metadata_extraction_succeeded(
                "missing",
                metadata,
                session_maker=session_maker_for(session),
            )
        )
        is False
    )
    assert (
        asyncio.run(
            processing_service.scan_file_for_threats(
                "missing",
                session_maker=session_maker_for(session),
            )
        )
        is False
    )
    assert (
        asyncio.run(
            processing_service.extract_file_metadata(
                "missing",
                session_maker=session_maker_for(session),
                storage_dir=tmp_path,
            )
        )
        is False
    )
    assert (
        asyncio.run(
            processing_service.send_file_alert(
                "missing",
                session_maker=session_maker_for(session),
            )
        )
        is False
    )
    assert (
        asyncio.run(
            processing_service.process_file_pipeline(
                "missing",
                session_maker=session_maker_for(session),
                storage_dir=tmp_path,
                metadata_builder=lambda _file, _path: metadata,
            )
        )
        is False
    )


def test_process_file_processing_job_returns_when_claim_fails(monkeypatch):
    session = Session()
    calls = []

    async def claim(session_arg, job_id):
        calls.append(("claim", session_arg, job_id))
        return None

    async def fail_pipeline(file_id):
        pytest.fail("pipeline should not run when job is not claimed")

    monkeypatch.setattr(
        processing_service.processing_job_repository,
        "claim_file_processing_job",
        claim,
    )

    asyncio.run(
        processing_service.process_file_processing_job(
            7,
            session_maker=session_maker_for(session),
            pipeline=fail_pipeline,
        )
    )

    assert calls == [("claim", session, 7)]
    assert session.commits == 1


def test_process_file_processing_job_uses_default_pipeline_and_marks_success(
    monkeypatch,
):
    session = Session()
    session_maker = session_maker_for(session)
    claimed = SimpleNamespace(id=8, file_id="file-8")
    calls = []

    async def claim(session_arg, job_id):
        calls.append(("claim", session_arg, job_id))
        return claimed

    async def pipeline(file_id, *, session_maker):
        calls.append(("pipeline", file_id, session_maker))
        return True

    async def mark_succeeded(session_arg, job_id):
        calls.append(("succeeded", session_arg, job_id))

    monkeypatch.setattr(
        processing_service.processing_job_repository,
        "claim_file_processing_job",
        claim,
    )
    monkeypatch.setattr(processing_service, "process_file_pipeline", pipeline)
    monkeypatch.setattr(
        processing_service.processing_job_repository,
        "mark_file_processing_job_succeeded",
        mark_succeeded,
    )

    asyncio.run(
        processing_service.process_file_processing_job(
            8,
            session_maker=session_maker,
        )
    )

    assert calls == [
        ("claim", session, 8),
        ("pipeline", "file-8", session_maker),
        ("succeeded", session, 8),
    ]
    assert session.commits == 2


def test_process_file_processing_job_marks_failed_when_pipeline_returns_false(
    monkeypatch,
):
    session = Session()
    claimed = SimpleNamespace(id=9, file_id="missing-file")
    calls = []

    async def claim(session_arg, job_id):
        calls.append(("claim", job_id))
        return claimed

    async def pipeline(file_id):
        calls.append(("pipeline", file_id))
        return False

    async def mark_failed(session_arg, job_id, error):
        calls.append(("failed", session_arg, job_id, error))

    monkeypatch.setattr(
        processing_service.processing_job_repository,
        "claim_file_processing_job",
        claim,
    )
    monkeypatch.setattr(
        processing_service.processing_job_repository,
        "mark_file_processing_job_failed",
        mark_failed,
    )

    asyncio.run(
        processing_service.process_file_processing_job(
            9,
            session_maker=session_maker_for(session),
            pipeline=pipeline,
        )
    )

    assert calls == [
        ("claim", 9),
        ("pipeline", "missing-file"),
        ("failed", session, 9, "file record not found"),
    ]


def test_process_file_processing_job_marks_failed_and_reraises_pipeline_error(
    monkeypatch,
):
    session = Session()
    claimed = SimpleNamespace(id=10, file_id="file-10")
    calls = []
    error = RuntimeError("parser exploded")

    async def claim(session_arg, job_id):
        calls.append(("claim", job_id))
        return claimed

    async def pipeline(file_id):
        calls.append(("pipeline", file_id))
        raise error

    async def mark_failed(session_arg, job_id, detail):
        calls.append(("failed", session_arg, job_id, detail))

    monkeypatch.setattr(
        processing_service.processing_job_repository,
        "claim_file_processing_job",
        claim,
    )
    monkeypatch.setattr(
        processing_service.processing_job_repository,
        "mark_file_processing_job_failed",
        mark_failed,
    )

    with pytest.raises(RuntimeError) as exc_info:
        asyncio.run(
            processing_service.process_file_processing_job(
                10,
                session_maker=session_maker_for(session),
                pipeline=pipeline,
            )
        )

    assert exc_info.value is error
    assert calls == [
        ("claim", 10),
        ("pipeline", "file-10"),
        ("failed", session, 10, "RuntimeError: parser exploded"),
    ]


def test_drain_pending_jobs_uses_default_and_injected_processors(monkeypatch):
    session = Session()
    session_maker = session_maker_for(session)
    calls = []

    async def list_job_ids(session_arg, *, limit):
        calls.append(("list", session_arg, limit))
        return [1, 2]

    async def default_processor(job_id, *, session_maker):
        calls.append(("default", job_id, session_maker))

    async def injected_processor(job_id):
        calls.append(("injected", job_id))

    monkeypatch.setattr(
        processing_service.processing_job_repository,
        "list_runnable_file_processing_job_ids",
        list_job_ids,
    )
    monkeypatch.setattr(
        processing_service,
        "process_file_processing_job",
        default_processor,
    )

    default_count = asyncio.run(
        processing_service.drain_pending_file_processing_jobs(
            session_maker=session_maker,
            limit=2,
        )
    )
    injected_count = asyncio.run(
        processing_service.drain_pending_file_processing_jobs(
            session_maker=session_maker,
            limit=3,
            job_processor=injected_processor,
        )
    )

    assert default_count == 2
    assert injected_count == 2
    assert calls == [
        ("list", session, 2),
        ("default", 1, session_maker),
        ("default", 2, session_maker),
        ("list", session, 3),
        ("injected", 1),
        ("injected", 2),
    ]


def test_worker_loop_creates_and_recreates_closed_event_loop():
    original_loop = tasks._worker_loop

    async def value(result):
        return result

    try:
        tasks._worker_loop = None
        assert tasks.run_in_worker_loop(value("first")) == "first"
        created_loop = tasks._worker_loop
        assert created_loop is not None

        assert tasks.run_in_worker_loop(value("same-loop")) == "same-loop"
        assert tasks._worker_loop is created_loop

        created_loop.close()
        assert tasks.run_in_worker_loop(value("second")) == "second"
        assert tasks._worker_loop is not created_loop
    finally:
        if tasks._worker_loop is not None and not tasks._worker_loop.is_closed():
            tasks._worker_loop.close()
        tasks._worker_loop = original_loop
        asyncio.set_event_loop(None)


def test_worker_metadata_and_scan_wrappers(monkeypatch, tmp_path):
    processing_module = importlib.import_module("src.services.file_processing")
    text_path = tmp_path / "sample.txt"
    pdf_path = tmp_path / "sample.pdf"
    text_path.write_text("first\nsecond", encoding="utf-8")
    pdf_path.write_bytes(b"%PDF /Type /Page /Type /Page")

    assert b"first" in list(tasks._iter_file_chunks(text_path, chunk_size=5))[0]
    assert tasks._read_text_metadata(text_path) == {"line_count": 2, "char_count": 12}
    assert tasks._count_bytes_pattern(pdf_path, b"/Type /Page") == 2

    file_item = make_file(
        original_name="sample.txt",
        stored_name="sample.txt",
        mime_type="text/plain",
        size=12,
    )
    assert tasks._build_file_metadata(file_item, text_path) == {
        "extension": ".txt",
        "size_bytes": 12,
        "mime_type": "text/plain",
        "line_count": 2,
        "char_count": 12,
    }

    scan_calls = []

    def fake_apply_scan_result(item):
        scan_calls.append(item)

    async def fake_write_terminal_alert(session, item):
        return ("alert", session, item)

    monkeypatch.setattr(processing_module, "apply_scan_result", fake_apply_scan_result)
    monkeypatch.setattr(
        processing_module,
        "write_terminal_alert",
        fake_write_terminal_alert,
    )

    tasks._apply_scan_result(file_item)
    assert scan_calls == [file_item]
    assert (
        asyncio.run(tasks._write_terminal_alert("session", file_item))
        == ("alert", "session", file_item)
    )


def test_worker_async_service_wrappers_pass_expected_dependencies(
    monkeypatch,
    tmp_path,
):
    calls = []

    class ProcessingService:
        async def process_file_pipeline(self, file_id, **kwargs):
            calls.append(("pipeline", file_id, kwargs))
            return True

        async def process_file_processing_job(self, job_id, **kwargs):
            calls.append(("job", job_id, kwargs))

        async def drain_pending_file_processing_jobs(self, **kwargs):
            calls.append(("drain", kwargs))
            return 3

    monkeypatch.setattr(tasks, "_processing_service", lambda: ProcessingService())
    monkeypatch.setattr(tasks, "_storage_dir", lambda: tmp_path)

    assert asyncio.run(tasks._process_file_pipeline("file-1")) is True
    asyncio.run(tasks._process_file_processing_job(12))
    assert asyncio.run(tasks._drain_pending_file_processing_jobs(limit=4)) == 3

    pipeline_kwargs = calls[0][2]
    job_kwargs = calls[1][2]
    drain_kwargs = calls[2][1]
    assert calls[0][:2] == ("pipeline", "file-1")
    assert pipeline_kwargs["session_maker"] is tasks._async_session_maker
    assert pipeline_kwargs["storage_dir"] == tmp_path
    assert pipeline_kwargs["scan_applier"] is tasks._apply_scan_result
    assert pipeline_kwargs["metadata_builder"] is tasks._build_file_metadata
    assert pipeline_kwargs["terminal_alert_writer"] is tasks._write_terminal_alert
    assert calls[1][:2] == ("job", 12)
    assert job_kwargs["session_maker"] is tasks._async_session_maker
    assert job_kwargs["pipeline"] is tasks._process_file_pipeline
    assert drain_kwargs["session_maker"] is tasks._async_session_maker
    assert drain_kwargs["limit"] == 4
    assert drain_kwargs["job_processor"] is tasks._process_file_processing_job


def test_celery_task_entrypoints_delegate_to_worker_loop(monkeypatch):
    calls = []

    async def fake_process_job(job_id):
        calls.append(("job", job_id))

    async def fake_drain(limit):
        calls.append(("drain", limit))
        return limit

    def run(coroutine):
        return asyncio.run(coroutine)

    monkeypatch.setattr(tasks, "_process_file_processing_job", fake_process_job)
    monkeypatch.setattr(tasks, "_drain_pending_file_processing_jobs", fake_drain)
    monkeypatch.setattr(tasks, "run_in_worker_loop", run)

    assert tasks.process_file_processing_job.run(21) is None
    assert tasks.process_pending_file_processing_jobs.run(5) is None
    assert calls == [("job", 21), ("drain", 5)]


def test_dispatcher_publishes_file_processing_job(monkeypatch):
    calls = []

    class CeleryApp:
        def send_task(self, task_name, args):
            calls.append((task_name, args))

    monkeypatch.setattr(dispatcher, "celery_app", CeleryApp())

    dispatcher.publish_file_processing_job(42)

    assert calls == [("src.workers.tasks.process_file_processing_job", (42,))]
