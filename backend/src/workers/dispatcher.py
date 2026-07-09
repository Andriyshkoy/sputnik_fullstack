from src.workers.celery_app import FILE_PROCESSING_JOB_TASK, celery_app


def publish_file_processing_job(job_id: int) -> None:
    celery_app.send_task(FILE_PROCESSING_JOB_TASK, args=(job_id,))
