from datetime import datetime

from pydantic import BaseModel, field_validator

from app.models.device import Vendor, DeviceStatus


class DeviceCreate(BaseModel):
    name: str
    ip_address: str
    vendor: Vendor = Vendor.MIKROTIK
    api_username: str | None = None
    api_password: str | None = None
    api_port: int | None = 8728
    location: str | None = None


class DeviceOut(BaseModel):
    id: str
    name: str
    ip_address: str
    mac_address: str | None
    vendor: Vendor
    model: str | None
    serial_number: str | None
    os_version: str | None
    firmware: str | None
    location: str | None
    status: DeviceStatus
    uptime_seconds: int | None
    health_score: float | None
    is_managed: bool
    last_seen_at: datetime | None

    @field_validator("id", mode="before")
    @classmethod
    def _uuid_to_str(cls, v):
        return str(v)

    class Config:
        from_attributes = True


class InterfaceOut(BaseModel):
    interface_name: str
    is_up: bool
    rx_bps: float | None
    tx_bps: float | None
    rx_errors: int | None
    tx_drops: int | None
    utilization_percent: float | None
    speed_mbps: float | None

    class Config:
        from_attributes = True


class DhcpPoolOut(BaseModel):
    pool_name: str
    network_cidr: str | None
    total_addresses: int | None
    used_addresses: int | None
    used_percent: float | None

    class Config:
        from_attributes = True


class DiscoveryRequest(BaseModel):
    subnet: str  # CIDR, e.g. "192.168.10.0/24"


class DiscoveredHost(BaseModel):
    ip_address: str
    mac_address: str | None = None
    vendor_guess: str | None = None
    open_ports: list[int] = []
    likely_mikrotik: bool = False
