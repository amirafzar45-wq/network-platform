from app.database import SessionLocal
from app.models.device import Device
from app.services import alert_engine, health_service, backup_service
from app.workers.celery_app import celery_app


@celery_app.task
def poll_all_devices():
    db = SessionLocal()
    try:
        devices = db.query(Device).filter(Device.is_managed.is_(True)).all()
        for device in devices:
            health_service.poll_device(db, device)
    finally:
        db.close()


@celery_app.task
def evaluate_all_alerts():
    db = SessionLocal()
    try:
        devices = db.query(Device).all()
        for device in devices:
            alert_engine.evaluate_device(db, device)
    finally:
        db.close()


@celery_app.task
def backup_all_devices():
    db = SessionLocal()
    try:
        devices = db.query(Device).filter(Device.is_managed.is_(True)).all()
        for device in devices:
            backup_service.backup_device_config(db, device, note="scheduled nightly backup")
    finally:
        db.close()
