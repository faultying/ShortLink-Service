from celery import Celery
from app.core.config import settings

celery_app = Celery(
    "shortlink_tasks",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL,
    include=["app.tasks.celery_tasks"]
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="Asia/Shanghai",
    enable_utc=False,
    task_track_started=True,
    task_time_limit=30,
    task_soft_time_limit=20,
    worker_max_tasks_per_child=1000,
    worker_prefetch_multiplier=1,
    broker_connection_retry_on_startup=True,
)

celery_app.conf.beat_schedule = {
    "clean_expired_links": {
        "task": "app.tasks.celery_tasks.clean_expired_links",
        "schedule": 3600.0,
    },
}