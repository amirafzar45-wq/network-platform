import uuid
from datetime import datetime

from sqlalchemy import Column, String, DateTime, Text, ForeignKey
from sqlalchemy.dialects.postgresql import UUID

from app.database import Base


class AuditLog(Base):
    """Every meaningful action gets logged here (section 29)."""

    __tablename__ = "audit_logs"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    action = Column(String, nullable=False)  # e.g. "config_backup", "firewall_rule_changed"
    device_id = Column(UUID(as_uuid=True), ForeignKey("devices.id"), nullable=True)
    detail = Column(Text, nullable=True)  # free-form / JSON string of before-after etc.
    result = Column(String, default="SUCCESS")
    timestamp = Column(DateTime, default=datetime.utcnow)
