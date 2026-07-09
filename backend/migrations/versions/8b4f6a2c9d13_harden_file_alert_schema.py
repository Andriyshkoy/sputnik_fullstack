"""harden file and alert schema

Revision ID: 8b4f6a2c9d13
Revises: 0d6439d2e79f
Create Date: 2026-07-08 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "8b4f6a2c9d13"
down_revision: str | Sequence[str] | None = "0d6439d2e79f"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


FILE_PROCESSING_JOB_TYPE = "file_processing"
PROCESSING_JOB_MAX_ATTEMPTS = 3


CHECK_CONSTRAINTS = (
    ("files", "ck_files_size_non_negative", "size >= 0"),
    (
        "files",
        "ck_files_processing_status",
        "processing_status IN ('uploaded', 'processing', 'processed', 'failed')",
    ),
    (
        "files",
        "ck_files_scan_status",
        "scan_status IS NULL OR scan_status IN ('clean', 'suspicious', 'failed')",
    ),
    ("alerts", "ck_alerts_level", "level IN ('info', 'warning', 'critical')"),
)


def _execute(sql: str) -> None:
    op.execute(sql)


def _add_check_constraint_not_valid(
    table_name: str, constraint_name: str, condition: str
) -> None:
    _execute(
        f"ALTER TABLE {table_name} "
        f"ADD CONSTRAINT {constraint_name} CHECK ({condition}) NOT VALID"
    )


def _validate_check_constraint(table_name: str, constraint_name: str) -> None:
    _execute(f"ALTER TABLE {table_name} VALIDATE CONSTRAINT {constraint_name}")


def _cleanup_dirty_existing_data() -> None:
    _execute("UPDATE files SET size = 0 WHERE size IS NULL OR size < 0")
    _execute(
        "UPDATE files SET processing_status = 'uploaded' "
        "WHERE processing_status IS NULL "
        "OR processing_status NOT IN ('uploaded', 'processing', 'processed', 'failed')"
    )
    _execute(
        "UPDATE files SET scan_status = NULL "
        "WHERE scan_status IS NOT NULL "
        "AND scan_status NOT IN ('clean', 'suspicious', 'failed')"
    )
    _execute(
        "UPDATE files SET requires_attention = false WHERE requires_attention IS NULL"
    )
    _execute(
        "UPDATE alerts SET level = 'info' "
        "WHERE level IS NULL OR level NOT IN ('info', 'warning', 'critical')"
    )


def _backfill_processing_jobs() -> None:
    _execute(
        "INSERT INTO processing_jobs "
        "(file_id, job_type, status, attempts, max_attempts) "
        "SELECT id, "
        f"'{FILE_PROCESSING_JOB_TYPE}', "
        "'pending', "
        "0, "
        f"{PROCESSING_JOB_MAX_ATTEMPTS} "
        "FROM files "
        "WHERE processing_status IN ('uploaded', 'processing') "
        "ON CONFLICT ON CONSTRAINT uq_processing_jobs_file_id_job_type DO NOTHING"
    )


def upgrade() -> None:
    """Upgrade schema."""
    op.alter_column(
        "files",
        "processing_status",
        existing_type=sa.String(length=50),
        server_default="uploaded",
        existing_nullable=False,
    )
    op.alter_column(
        "files",
        "requires_attention",
        existing_type=sa.Boolean(),
        server_default=sa.text("false"),
        existing_nullable=False,
    )

    op.add_column(
        "alerts", sa.Column("dedupe_key", sa.String(length=255), nullable=True)
    )

    op.create_table(
        "processing_jobs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("file_id", sa.String(length=36), nullable=False),
        sa.Column(
            "job_type",
            sa.String(length=50),
            server_default=FILE_PROCESSING_JOB_TYPE,
            nullable=False,
        ),
        sa.Column(
            "status", sa.String(length=50), server_default="pending", nullable=False
        ),
        sa.Column("attempts", sa.Integer(), server_default="0", nullable=False),
        sa.Column(
            "max_attempts",
            sa.Integer(),
            server_default=str(PROCESSING_JOB_MAX_ATTEMPTS),
            nullable=False,
        ),
        sa.Column("last_error", sa.String(length=1000), nullable=True),
        sa.Column("available_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            f"job_type IN ('{FILE_PROCESSING_JOB_TYPE}')",
            name="ck_processing_jobs_job_type",
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'processing', 'succeeded', 'failed')",
            name="ck_processing_jobs_status",
        ),
        sa.CheckConstraint(
            "attempts >= 0", name="ck_processing_jobs_attempts_non_negative"
        ),
        sa.CheckConstraint(
            "max_attempts > 0", name="ck_processing_jobs_max_attempts_positive"
        ),
        sa.ForeignKeyConstraint(
            ["file_id"],
            ["files.id"],
            name="fk_processing_jobs_file_id_files",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "file_id", "job_type", name="uq_processing_jobs_file_id_job_type"
        ),
    )

    _cleanup_dirty_existing_data()
    _backfill_processing_jobs()

    for table_name, constraint_name, condition in CHECK_CONSTRAINTS:
        _add_check_constraint_not_valid(table_name, constraint_name, condition)

    for table_name, constraint_name, _condition in CHECK_CONSTRAINTS:
        _validate_check_constraint(table_name, constraint_name)

    op.drop_constraint("alerts_file_id_fkey", "alerts", type_="foreignkey")
    op.create_foreign_key(
        "fk_alerts_file_id_files",
        "alerts",
        "files",
        ["file_id"],
        ["id"],
        ondelete="CASCADE",
    )

    op.create_index("ix_alerts_file_id", "alerts", ["file_id"], unique=False)
    op.create_index("ix_files_created_at", "files", ["created_at"], unique=False)
    op.create_index("ix_alerts_created_at", "alerts", ["created_at"], unique=False)
    op.create_index(
        "uq_alerts_dedupe_key_not_null",
        "alerts",
        ["dedupe_key"],
        unique=True,
        postgresql_where=sa.text("dedupe_key IS NOT NULL"),
    )
    op.create_index(
        "ix_processing_jobs_file_id", "processing_jobs", ["file_id"], unique=False
    )
    op.create_index(
        "ix_processing_jobs_status_available_at",
        "processing_jobs",
        ["status", "available_at"],
        unique=False,
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(
        "ix_processing_jobs_status_available_at", table_name="processing_jobs"
    )
    op.drop_index("ix_processing_jobs_file_id", table_name="processing_jobs")
    op.drop_index("uq_alerts_dedupe_key_not_null", table_name="alerts")
    op.drop_index("ix_alerts_created_at", table_name="alerts")
    op.drop_index("ix_files_created_at", table_name="files")
    op.drop_index("ix_alerts_file_id", table_name="alerts")

    op.drop_constraint("fk_alerts_file_id_files", "alerts", type_="foreignkey")
    op.create_foreign_key(
        "alerts_file_id_fkey",
        "alerts",
        "files",
        ["file_id"],
        ["id"],
    )

    op.drop_table("processing_jobs")

    op.drop_constraint("ck_alerts_level", "alerts", type_="check")
    op.drop_constraint("ck_files_scan_status", "files", type_="check")
    op.drop_constraint("ck_files_processing_status", "files", type_="check")
    op.drop_constraint("ck_files_size_non_negative", "files", type_="check")
    op.drop_column("alerts", "dedupe_key")

    op.alter_column(
        "files",
        "requires_attention",
        existing_type=sa.Boolean(),
        server_default=None,
        existing_nullable=False,
    )
    op.alter_column(
        "files",
        "processing_status",
        existing_type=sa.String(length=50),
        server_default=None,
        existing_nullable=False,
    )
