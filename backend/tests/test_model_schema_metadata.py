import importlib.util
import os
import sys
from pathlib import Path
from typing import Any

from sqlalchemy import CheckConstraint, UniqueConstraint

BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT))

os.environ.setdefault("POSTGRES_USER", "test")
os.environ.setdefault("POSTGRES_PASSWORD", "test")
os.environ.setdefault("POSTGRES_HOST", "localhost")
os.environ.setdefault("PGPORT", "5432")
os.environ.setdefault("POSTGRES_DB", "test")

from src.models import Alert, ProcessingJob, StoredFile  # noqa: E402


def _check_constraint(table, name: str) -> CheckConstraint:
    for constraint in table.constraints:
        if isinstance(constraint, CheckConstraint) and constraint.name == name:
            return constraint
    raise AssertionError(f"{table.name} is missing check constraint {name}")


def _unique_constraints(table) -> list[UniqueConstraint]:
    return [
        constraint
        for constraint in table.constraints
        if isinstance(constraint, UniqueConstraint)
    ]


def _load_migration(module_name: str, path: Path):
    spec = importlib.util.spec_from_file_location(module_name, path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _normalize_sql(sql: str) -> str:
    return " ".join(sql.split())


class RecordingOp:
    def __init__(self) -> None:
        self.calls: list[tuple[str, tuple[Any, ...], dict[str, Any]]] = []

    def __getattr__(self, name: str):
        def record(*args, **kwargs):
            self.calls.append((name, args, kwargs))

        return record


def test_file_metadata_declares_status_defaults_checks_and_created_at_index():
    files = StoredFile.__table__

    assert files.c.processing_status.default.arg == "uploaded"
    assert str(files.c.processing_status.server_default.arg) == "uploaded"
    assert files.c.requires_attention.default.arg is False
    assert str(files.c.requires_attention.server_default.arg).lower() == "false"
    assert "ix_files_created_at" in {index.name for index in files.indexes}

    size_check = _check_constraint(files, "ck_files_size_non_negative")
    assert str(size_check.sqltext) == "size >= 0"

    processing_status_check = str(
        _check_constraint(files, "ck_files_processing_status").sqltext
    )
    for status in ("uploaded", "processing", "processed", "failed"):
        assert f"'{status}'" in processing_status_check

    scan_status_check = str(_check_constraint(files, "ck_files_scan_status").sqltext)
    assert "scan_status IS NULL" in scan_status_check
    for status in ("clean", "suspicious", "failed"):
        assert f"'{status}'" in scan_status_check


def test_scan_status_constraint_allows_failed_failure_path_value():
    scan_status_check = str(
        _check_constraint(StoredFile.__table__, "ck_files_scan_status").sqltext
    )

    assert "'failed'" in scan_status_check


def test_alert_metadata_declares_level_check_indexes_fk_cascade_and_relationships():
    alerts = Alert.__table__

    level_check = str(_check_constraint(alerts, "ck_alerts_level").sqltext)
    for level in ("info", "warning", "critical"):
        assert f"'{level}'" in level_check

    alert_unique_constraints = _unique_constraints(alerts)
    unique_names = {constraint.name for constraint in alert_unique_constraints}
    unique_columns = [
        list(constraint.columns.keys()) for constraint in alert_unique_constraints
    ]

    assert "uq_alerts_file_level_message" not in unique_names
    assert ["file_id", "level", "message"] not in unique_columns
    assert alerts.c.dedupe_key.nullable is True

    assert {"ix_alerts_file_id", "ix_alerts_created_at"} <= {
        index.name for index in alerts.indexes
    }
    dedupe_index = next(
        index
        for index in alerts.indexes
        if index.name == "uq_alerts_dedupe_key_not_null"
    )
    assert dedupe_index.unique is True
    assert list(dedupe_index.columns.keys()) == ["dedupe_key"]
    assert (
        str(dedupe_index.dialect_options["postgresql"]["where"])
        == "dedupe_key IS NOT NULL"
    )

    foreign_key = next(iter(alerts.c.file_id.foreign_keys))
    assert foreign_key.constraint.name == "fk_alerts_file_id_files"
    assert foreign_key.ondelete == "CASCADE"

    assert StoredFile.alerts.property.mapper.class_ is Alert
    assert StoredFile.alerts.property.back_populates == "file"
    assert StoredFile.alerts.property.passive_deletes is True
    assert Alert.file.property.mapper.class_ is StoredFile
    assert Alert.file.property.back_populates == "alerts"


def test_processing_job_metadata_declares_durable_file_processing_outbox():
    jobs = ProcessingJob.__table__

    assert jobs.c.job_type.default.arg == "file_processing"
    assert str(jobs.c.job_type.server_default.arg) == "file_processing"
    assert jobs.c.status.default.arg == "pending"
    assert str(jobs.c.status.server_default.arg) == "pending"
    assert jobs.c.attempts.default.arg == 0
    assert str(jobs.c.attempts.server_default.arg) == "0"
    assert jobs.c.max_attempts.default.arg == 3
    assert str(jobs.c.max_attempts.server_default.arg) == "3"

    status_check = str(_check_constraint(jobs, "ck_processing_jobs_status").sqltext)
    for status in ("pending", "processing", "succeeded", "failed"):
        assert f"'{status}'" in status_check

    job_type_check = str(_check_constraint(jobs, "ck_processing_jobs_job_type").sqltext)
    assert "'file_processing'" in job_type_check
    assert (
        str(_check_constraint(jobs, "ck_processing_jobs_attempts_non_negative").sqltext)
        == "attempts >= 0"
    )
    assert (
        str(_check_constraint(jobs, "ck_processing_jobs_max_attempts_positive").sqltext)
        == "max_attempts > 0"
    )

    unique_constraints = _unique_constraints(jobs)
    assert ["file_id", "job_type"] in [
        list(constraint.columns.keys()) for constraint in unique_constraints
    ]
    assert {"ix_processing_jobs_file_id", "ix_processing_jobs_status_available_at"} <= {
        index.name for index in jobs.indexes
    }

    foreign_key = next(iter(jobs.c.file_id.foreign_keys))
    assert foreign_key.constraint.name == "fk_processing_jobs_file_id_files"
    assert foreign_key.ondelete == "CASCADE"

    assert StoredFile.processing_jobs.property.mapper.class_ is ProcessingJob
    assert StoredFile.processing_jobs.property.back_populates == "file"
    assert StoredFile.processing_jobs.property.passive_deletes is True
    assert ProcessingJob.file.property.mapper.class_ is StoredFile
    assert ProcessingJob.file.property.back_populates == "processing_jobs"


def test_hardening_migration_declares_schema_changes_without_postgres():
    migration = _load_migration(
        "harden_file_alert_schema",
        BACKEND_ROOT
        / "migrations"
        / "versions"
        / "8b4f6a2c9d13_harden_file_alert_schema.py",
    )
    recorder = RecordingOp()
    migration.op = recorder

    migration.upgrade()

    executed_sql = [
        args[0] for name, args, _kwargs in recorder.calls if name == "execute"
    ]
    normalized_sql = [_normalize_sql(sql) for sql in executed_sql]
    assert not any(
        name == "create_check_constraint" for name, _args, _kwargs in recorder.calls
    )

    execute_calls = [
        (call_index, args[0])
        for call_index, (name, args, _kwargs) in enumerate(recorder.calls)
        if name == "execute"
    ]
    cleanup_fragments = (
        "UPDATE files SET size = 0",
        "UPDATE files SET processing_status = 'uploaded'",
        "UPDATE files SET scan_status = NULL",
        "UPDATE files SET requires_attention = false",
        "UPDATE alerts SET level = 'info'",
    )
    cleanup_indexes = [
        next(
            call_index
            for call_index, sql in execute_calls
            if fragment in _normalize_sql(sql)
        )
        for fragment in cleanup_fragments
    ]
    add_constraint_indexes = [
        call_index
        for call_index, sql in execute_calls
        if "ADD CONSTRAINT" in _normalize_sql(sql)
    ]
    assert max(cleanup_indexes) < min(add_constraint_indexes)

    for constraint_name in (
        "ck_files_processing_status",
        "ck_files_scan_status",
        "ck_files_size_non_negative",
        "ck_alerts_level",
    ):
        assert any(
            f"ADD CONSTRAINT {constraint_name}" in sql and "NOT VALID" in sql
            for sql in executed_sql
        )
        assert any(
            f"VALIDATE CONSTRAINT {constraint_name}" in sql for sql in executed_sql
        )

    assert any(
        "UPDATE files SET processing_status = 'uploaded'" in sql for sql in executed_sql
    )
    assert any("UPDATE files SET scan_status = NULL" in sql for sql in executed_sql)
    assert any("UPDATE alerts SET level = 'info'" in sql for sql in executed_sql)

    backfill_sql = next(
        sql for sql in normalized_sql if "INSERT INTO processing_jobs" in sql
    )
    assert (
        "INSERT INTO processing_jobs "
        "(file_id, job_type, status, attempts, max_attempts)"
    ) in backfill_sql
    assert (
        "SELECT id, 'file_processing', 'pending', 0, 3 "
        "FROM files "
        "WHERE processing_status IN ('uploaded', 'processing')"
    ) in backfill_sql
    assert (
        "ON CONFLICT ON CONSTRAINT uq_processing_jobs_file_id_job_type DO NOTHING"
    ) in backfill_sql

    assert any(
        name == "alter_column"
        and args[:2] == ("files", "processing_status")
        and kwargs["server_default"] == "uploaded"
        for name, args, kwargs in recorder.calls
    )
    assert any(
        name == "alter_column"
        and args[:2] == ("files", "requires_attention")
        and str(kwargs["server_default"]).lower() == "false"
        for name, args, kwargs in recorder.calls
    )
    assert any(
        name == "add_column"
        and args[0] == "alerts"
        and args[1].name == "dedupe_key"
        and args[1].nullable is True
        for name, args, _kwargs in recorder.calls
    )
    assert any(
        name == "create_table" and args[0] == "processing_jobs"
        for name, args, _kwargs in recorder.calls
    )
    assert any(
        name == "create_foreign_key"
        and args[:5]
        == (
            "fk_alerts_file_id_files",
            "alerts",
            "files",
            ["file_id"],
            ["id"],
        )
        and kwargs["ondelete"] == "CASCADE"
        for name, args, kwargs in recorder.calls
    )
    assert not any(
        name == "create_unique_constraint" for name, _args, _kwargs in recorder.calls
    )
    assert not any(
        name == "create_index"
        and args[1] == "alerts"
        and tuple(args[2]) == ("file_id", "level", "message")
        and kwargs.get("unique") is True
        for name, args, kwargs in recorder.calls
    )

    indexes = {
        (args[0], args[1], tuple(args[2]))
        for name, args, _kwargs in recorder.calls
        if name == "create_index"
    }
    assert ("ix_alerts_file_id", "alerts", ("file_id",)) in indexes
    assert ("ix_files_created_at", "files", ("created_at",)) in indexes
    assert ("ix_alerts_created_at", "alerts", ("created_at",)) in indexes
    assert ("ix_processing_jobs_file_id", "processing_jobs", ("file_id",)) in indexes
    assert (
        "ix_processing_jobs_status_available_at",
        "processing_jobs",
        ("status", "available_at"),
    ) in indexes

    assert any(
        name == "create_index"
        and args[:3] == ("uq_alerts_dedupe_key_not_null", "alerts", ["dedupe_key"])
        and kwargs["unique"] is True
        and str(kwargs["postgresql_where"]) == "dedupe_key IS NOT NULL"
        for name, args, kwargs in recorder.calls
    )
