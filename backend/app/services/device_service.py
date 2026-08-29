from sqlalchemy.orm import Session

from app.core.crypto import encrypt_secret
from app.models.device import Device, DeviceStatus
from app.providers.factory import get_provider
from app.schemas.device import DeviceCreate


def register_device(db: Session, payload: DeviceCreate) -> Device:
    device = Device(
        name=payload.name,
        ip_address=payload.ip_address,
        vendor=payload.vendor,
        api_username=payload.api_username,
        api_port=payload.api_port,
        location=payload.location,
        discovered_via="manual",
    )

    if payload.api_username and payload.api_password:
        device.api_password_encrypted = encrypt_secret(payload.api_password)
        provider = get_provider(device, payload.api_password)
        try:
            provider.connect()
            if provider.test_connection():
                identity = provider.get_identity()
                device.model = identity.get("model")
                device.os_version = identity.get("os_version")
                device.serial_number = identity.get("serial_number")
                device.firmware = identity.get("firmware")
                device.is_managed = True
                device.status = DeviceStatus.ONLINE
            else:
                device.status = DeviceStatus.UNKNOWN
        finally:
            provider.disconnect()

    db.add(device)
    db.commit()
    db.refresh(device)
    return device


def network_health_summary(db: Session) -> dict:
    """Overall Network Health rollup for the dashboard (section 16 / 37)."""
    devices = db.query(Device).all()
    if not devices:
        return {"network_health": None, "devices_online": 0, "devices_total": 0}

    scored = [d.health_score for d in devices if d.health_score is not None]
    avg_health = round(sum(scored) / len(scored), 1) if scored else None
    online = sum(1 for d in devices if d.status == DeviceStatus.ONLINE)

    return {
        "network_health": avg_health,
        "devices_online": online,
        "devices_total": len(devices),
    }
