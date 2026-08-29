import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    Column, String, DateTime, Enum, Float, Integer, Boolean, ForeignKey, JSON
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.database import Base


class Vendor(str, enum.Enum):
    MIKROTIK = "mikrotik"
    CISCO = "cisco"
    FORTIGATE = "fortigate"
    HUAWEI = "huawei"
    ARUBA = "aruba"
    GENERIC_SNMP = "generic_snmp"
    UNKNOWN = "unknown"


class DeviceStatus(str, enum.Enum):
    ONLINE = "online"
    OFFLINE = "offline"
    UNKNOWN = "unknown"


class Device(Base):
    """Device inventory entry (section 4 of the spec)."""

    __tablename__ = "devices"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String, nullable=False)
    ip_address = Column(String, nullable=False, index=True)
    mac_address = Column(String, nullable=True)
    vendor = Column(Enum(Vendor), default=Vendor.UNKNOWN)
    model = Column(String, nullable=True)
    serial_number = Column(String, nullable=True)
    os_version = Column(String, nullable=True)
    firmware = Column(String, nullable=True)
    location = Column(String, nullable=True)

    # Connection credentials for API-manageable devices (e.g. MikroTik RouterOS API)
    api_username = Column(String, nullable=True)
    api_password_encrypted = Column(String, nullable=True)
    api_port = Column(Integer, default=8728)
    use_tls = Column(Boolean, default=False)

    status = Column(Enum(DeviceStatus), default=DeviceStatus.UNKNOWN)
    uptime_seconds = Column(Integer, nullable=True)
    health_score = Column(Float, nullable=True)

    is_managed = Column(Boolean, default=False)  # true once credentials verified
    discovered_via = Column(String, nullable=True)  # icmp/snmp/mikrotik_api/...

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    last_seen_at = Column(DateTime, nullable=True)

    metrics = relationship("DeviceMetricSample", back_populates="device", cascade="all, delete-orphan")
    interfaces = relationship("InterfaceSample", back_populates="device", cascade="all, delete-orphan")
    dhcp_pools = relationship("DhcpPoolSample", back_populates="device", cascade="all, delete-orphan")


class DeviceMetricSample(Base):
    """Point-in-time system metrics (CPU/RAM/Disk/Temp/Voltage) - section 6."""

    __tablename__ = "device_metric_samples"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    device_id = Column(UUID(as_uuid=True), ForeignKey("devices.id"), nullable=False)
    timestamp = Column(DateTime, default=datetime.utcnow, index=True)

    cpu_percent = Column(Float, nullable=True)
    memory_percent = Column(Float, nullable=True)
    disk_percent = Column(Float, nullable=True)
    temperature_c = Column(Float, nullable=True)
    voltage = Column(Float, nullable=True)
    uptime_seconds = Column(Integer, nullable=True)

    # WAN health (section 8), stored alongside the router's own sample for simplicity in V0.1
    wan_latency_ms = Column(Float, nullable=True)
    wan_packet_loss_percent = Column(Float, nullable=True)
    wan_jitter_ms = Column(Float, nullable=True)

    extra = Column(JSON, nullable=True)  # raw vendor-specific payload for later use

    device = relationship("Device", back_populates="metrics")


class InterfaceSample(Base):
    """Per-interface point-in-time stats (section 7)."""

    __tablename__ = "interface_samples"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    device_id = Column(UUID(as_uuid=True), ForeignKey("devices.id"), nullable=False)
    timestamp = Column(DateTime, default=datetime.utcnow, index=True)

    interface_name = Column(String, nullable=False)
    is_up = Column(Boolean, default=True)
    rx_bps = Column(Float, nullable=True)
    tx_bps = Column(Float, nullable=True)
    rx_packets = Column(Integer, nullable=True)
    tx_packets = Column(Integer, nullable=True)
    rx_errors = Column(Integer, nullable=True)
    tx_errors = Column(Integer, nullable=True)
    rx_drops = Column(Integer, nullable=True)
    tx_drops = Column(Integer, nullable=True)
    utilization_percent = Column(Float, nullable=True)
    speed_mbps = Column(Float, nullable=True)
    duplex = Column(String, nullable=True)

    device = relationship("Device", back_populates="interfaces")


class DhcpPoolSample(Base):
    """DHCP pool usage snapshot, used for the growth/prediction feature (section 9)."""

    __tablename__ = "dhcp_pool_samples"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    device_id = Column(UUID(as_uuid=True), ForeignKey("devices.id"), nullable=False)
    timestamp = Column(DateTime, default=datetime.utcnow, index=True)

    pool_name = Column(String, nullable=False)
    network_cidr = Column(String, nullable=True)
    total_addresses = Column(Integer, nullable=True)
    used_addresses = Column(Integer, nullable=True)
    used_percent = Column(Float, nullable=True)

    device = relationship("Device", back_populates="dhcp_pools")
