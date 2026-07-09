import os

from celery import Celery  # type: ignore[import-untyped]
from sqlalchemy.exc import OperationalError

DEFAULT_REDIS_URL = "redis://backend-redis:6379/0"
REDIS_URL = os.environ.get("REDIS_URL", DEFAULT_REDIS_URL)

FILE_PROCESSING_JOB_TASK = "src.workers.tasks.process_file_processing_job"
PROCESS_PENDING_FILE_PROCESSING_JOBS_TASK = (
    "src.workers.tasks.process_pending_file_processing_jobs"
)

TRANSIENT_TASK_EXCEPTIONS = (OperationalError, ConnectionError, TimeoutError)
TASK_RETRY_KWARGS = {"max_retries": 3}
TASK_OPTIONS = {
    "acks_late": True,
    "reject_on_worker_lost": True,
    "autoretry_for": TRANSIENT_TASK_EXCEPTIONS,
    "retry_backoff": True,
    "retry_backoff_max": 60,
    "retry_jitter": True,
    "retry_kwargs": TASK_RETRY_KWARGS,
}


def create_celery_app(broker_url: str = REDIS_URL) -> Celery:
    app = Celery("file_tasks", broker=broker_url, backend=None)
    app.conf.update(
        broker_url=broker_url,
        result_backend=None,
        task_ignore_result=True,
        task_store_errors_even_if_ignored=False,
        task_acks_late=True,
        task_reject_on_worker_lost=True,
        broker_connection_retry_on_startup=True,
        beat_schedule={
            "process-pending-file-processing-jobs": {
                "task": PROCESS_PENDING_FILE_PROCESSING_JOBS_TASK,
                "schedule": 10.0,
            },
        },
    )
    return app


celery_app = create_celery_app()
