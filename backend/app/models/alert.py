import enum
import uuid
from datetime import datetime

from sqlalchemy import Column, String, DateTime, Enum, ForeignKey, Text, Boolean
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.database import Base


class Severity(str, enum.Enum):
    CRITICAL = "critical"
    WARNING = "warning"
    INFO = "info"


class AlertStatus(str, enum.Enum):
    OPEN = "open"
    ACKNOWLEDGED = "acknowledged"
    RESOLVED = "resolved"


class Alert(Base):
    """Single raw alert fired by a rule (section 17)."""

    __tablename__ = "alerts"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    device_id = Column(UUID(as_uuid=True), ForeignKey("devices.id"), nullable=True)
    incident_id = Column(UUID(as_uuid=True), ForeignKey("incidents.id"), nullable=True)

    rule_name = Column(String, nullable=False)  # e.g. "cpu_high", "wan_down"
    severity = Column(Enum(Severity), nullable=False)
    status = Column(Enum(AlertStatus), default=AlertStatus.OPEN)
    message = Column(Text, nullable=False)

    triggered_at = Column(DateTime, default=datetime.utcnow)
    resolved_at = Column(DateTime, nullable=True)
    notified = Column(Boolean, default=False)

    incident = relationship("Incident", back_populates="alerts")


class Incident(Base):
    """Correlated group of alerts representing one real-world problem (section 18)."""

    __tablename__ = "incidents"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    title = Column(String, nullable=False)
    probable_cause = Column(Text, nullable=True)
    severity = Column(Enum(Severity), nullable=False, default=Severity.WARNING)
    status = Column(Enum(AlertStatus), default=AlertStatus.OPEN)

    opened_at = Column(DateTime, default=datetime.utcnow)
    closed_at = Column(DateTime, nullable=True)

    alerts = relationship("Alert", back_populates="incident")
