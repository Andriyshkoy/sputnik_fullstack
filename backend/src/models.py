from datetime import datetime

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    false,
    func,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from src.domain.processing_jobs import (
    FILE_PROCESSING_JOB_TYPE,
    PROCESSING_JOB_MAX_ATTEMPTS,
    PROCESSING_JOB_PENDING,
)


class Base(DeclarativeBase):
    pass


class StoredFile(Base):
    __tablename__ = "files"
    __table_args__ = (
        CheckConstraint("size >= 0", name="ck_files_size_non_negative"),
        CheckConstraint(
            "processing_status IN ('uploaded', 'processing', 'processed', 'failed')",
            name="ck_files_processing_status",
        ),
        CheckConstraint(
            "scan_status IS NULL OR scan_status IN ('clean', 'suspicious', 'failed')",
            name="ck_files_scan_status",
        ),
        Index("ix_files_created_at", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    original_name: Mapped[str] = mapped_column(String(255), nullable=False)
    stored_name: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    mime_type: Mapped[str] = mapped_column(String(255), nullable=False)
    size: Mapped[int] = mapped_column(Integer, nullable=False)
    processing_status: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="uploaded",
        server_default="uploaded",
    )
    scan_status: Mapped[str | None] = mapped_column(String(50), nullable=True)
    scan_details: Mapped[str | None] = mapped_column(String(500), nullable=True)
    metadata_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    requires_attention: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=false(),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
    alerts: Mapped[list[Alert]] = relationship(
        back_populates="file",
        passive_deletes=True,
    )
    processing_jobs: Mapped[list[ProcessingJob]] = relationship(
        back_populates="file",
        passive_deletes=True,
    )


class Alert(Base):
    __tablename__ = "alerts"
    __table_args__ = (
        CheckConstraint(
            "level IN ('info', 'warning', 'critical')", name="ck_alerts_level"
        ),
        Index("ix_alerts_file_id", "file_id"),
        Index("ix_alerts_created_at", "created_at"),
        Index(
            "uq_alerts_dedupe_key_not_null",
            "dedupe_key",
            unique=True,
            postgresql_where=text("dedupe_key IS NOT NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    file_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("files.id", name="fk_alerts_file_id_files", ondelete="CASCADE"),
        nullable=False,
    )
    level: Mapped[str] = mapped_column(String(50), nullable=False)
    message: Mapped[str] = mapped_column(String(500), nullable=False)
    dedupe_key: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    file: Mapped[StoredFile] = relationship(back_populates="alerts")


class ProcessingJob(Base):
    __tablename__ = "processing_jobs"
    __table_args__ = (
        CheckConstraint(
            f"job_type IN ('{FILE_PROCESSING_JOB_TYPE}')",
            name="ck_processing_jobs_job_type",
        ),
        CheckConstraint(
            "status IN ('pending', 'processing', 'succeeded', 'failed')",
            name="ck_processing_jobs_status",
        ),
        CheckConstraint(
            "attempts >= 0", name="ck_processing_jobs_attempts_non_negative"
        ),
        CheckConstraint(
            "max_attempts > 0", name="ck_processing_jobs_max_attempts_positive"
        ),
        UniqueConstraint(
            "file_id", "job_type", name="uq_processing_jobs_file_id_job_type"
        ),
        Index("ix_processing_jobs_file_id", "file_id"),
        Index("ix_processing_jobs_status_available_at", "status", "available_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    file_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey(
            "files.id", name="fk_processing_jobs_file_id_files", ondelete="CASCADE"
        ),
        nullable=False,
    )
    job_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default=FILE_PROCESSING_JOB_TYPE,
        server_default=FILE_PROCESSING_JOB_TYPE,
    )
    status: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default=PROCESSING_JOB_PENDING,
        server_default=PROCESSING_JOB_PENDING,
    )
    attempts: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    max_attempts: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=PROCESSING_JOB_MAX_ATTEMPTS,
        server_default=str(PROCESSING_JOB_MAX_ATTEMPTS),
    )
    last_error: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    available_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    finished_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_error_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
    file: Mapped[StoredFile] = relationship(back_populates="processing_jobs")
