import os
import hashlib
from datetime import datetime

from sqlalchemy.orm import Session

from app.config import settings
from app.core.crypto import decrypt_secret, encrypt_secret
from app.models.backup import ConfigBackup
from app.models.device import Device
from app.providers.factory import get_provider


def backup_device_config(db: Session, device: Device, note: str | None = None) -> ConfigBackup | None:
    if not device.is_managed or not device.api_password_encrypted:
        return None

    password = decrypt_secret(device.api_password_encrypted)
    provider = get_provider(device, password)

    try:
        provider.connect()
        config_text = provider.export_config()
    finally:
        provider.disconnect()

    os.makedirs(settings.backup_storage_path, exist_ok=True)
    timestamp = datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
    filename = f"{device.id}_{timestamp}.enc"
    file_path = os.path.join(settings.backup_storage_path, filename)

    # Config backups contain sensitive info (section 20) -> always store encrypted at rest.
    encrypted = encrypt_secret(config_text)
    with open(file_path, "w") as f:
        f.write(encrypted)

    checksum = hashlib.sha256(config_text.encode()).hexdigest()

    backup = ConfigBackup(
        device_id=device.id,
        file_path=file_path,
        checksum=checksum,
        note=note,
    )
    db.add(backup)
    db.commit()
    db.refresh(backup)
    return backup


def read_backup(backup: ConfigBackup) -> str:
    with open(backup.file_path) as f:
        encrypted = f.read()
    return decrypt_secret(encrypted)
