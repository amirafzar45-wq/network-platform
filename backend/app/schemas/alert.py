from datetime import datetime

from pydantic import BaseModel, field_validator

from app.models.alert import Severity, AlertStatus


class AlertOut(BaseModel):
    id: str
    device_id: str | None
    rule_name: str
    severity: Severity
    status: AlertStatus
    message: str
    triggered_at: datetime
    resolved_at: datetime | None

    @field_validator("id", "device_id", mode="before")
    @classmethod
    def _uuid_to_str(cls, v):
        return str(v) if v is not None else v

    class Config:
        from_attributes = True


class IncidentOut(BaseModel):
    id: str
    title: str
    probable_cause: str | None
    severity: Severity
    status: AlertStatus
    opened_at: datetime
    closed_at: datetime | None
    alerts: list[AlertOut] = []

    @field_validator("id", mode="before")
    @classmethod
    def _uuid_to_str(cls, v):
        return str(v)

    class Config:
        from_attributes = True
