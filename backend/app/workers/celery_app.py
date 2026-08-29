from celery import Celery
from celery.schedules import crontab

from app.config import settings

celery_app = Celery("network_platform", broker=settings.redis_url, backend=settings.redis_url)

celery_app.conf.timezone = "UTC"
celery_app.conf.beat_schedule = {
    "poll-all-devices-every-minute": {
        "task": "app.workers.tasks.poll_all_devices",
        "schedule": 60.0,
    },
    "evaluate-alerts-every-minute": {
        "task": "app.workers.tasks.evaluate_all_alerts",
        "schedule": 60.0,
    },
    "daily-config-backup": {
        "task": "app.workers.tasks.backup_all_devices",
        "schedule": crontab(hour=2, minute=0),
    },
}

celery_app.autodiscover_tasks(["app.workers"])
