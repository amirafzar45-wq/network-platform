import uuid
from datetime import datetime

from sqlalchemy import Column, String, DateTime, ForeignKey, Text
from sqlalchemy.dialects.postgresql import UUID

from app.database import Base


class ConfigBackup(Base):
    """Stored device configuration export (section 20)."""

    __tablename__ = "config_backups"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    device_id = Column(UUID(as_uuid=True), ForeignKey("devices.id"), nullable=False)
    file_path = Column(String, nullable=False)  # encrypted file on disk
    checksum = Column(String, nullable=True)
    taken_at = Column(DateTime, default=datetime.utcnow)
    note = Column(Text, nullable=True)
