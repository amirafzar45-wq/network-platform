"""
Vendor-agnostic provider interface.

Every vendor package (providers/mikrotik, providers/cisco, providers/fortigate, ...)
must implement this interface so the rest of the platform (discovery, monitoring
services, alert engine, API routes) never needs to know which vendor it's talking to.

This mirrors section 35 of the spec:

    Your Platform
           |
           |-- MikroTik
           |-- Cisco
           |-- FortiGate
           |-- Huawei
           |-- Generic SNMP
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass
class SystemInfo:
    cpu_percent: float | None = None
    memory_percent: float | None = None
    disk_percent: float | None = None
    temperature_c: float | None = None
    voltage: float | None = None
    uptime_seconds: int | None = None
    board_name: str | None = None
    architecture: str | None = None
    os_version: str | None = None
    firmware: str | None = None
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass
class InterfaceInfo:
    name: str
    is_up: bool
    rx_bps: float | None = None
    tx_bps: float | None = None
    rx_packets: int | None = None
    tx_packets: int | None = None
    rx_errors: int | None = None
    tx_errors: int | None = None
    rx_drops: int | None = None
    tx_drops: int | None = None
    speed_mbps: float | None = None
    duplex: str | None = None
    utilization_percent: float | None = None


@dataclass
class DhcpPoolInfo:
    name: str
    network_cidr: str | None
    total_addresses: int | None
    used_addresses: int | None
    used_percent: float | None


@dataclass
class RouteInfo:
    destination: str
    gateway: str | None
    distance: int | None
    active: bool
    dynamic: bool


@dataclass
class VpnTunnelInfo:
    kind: str  # wireguard / ipsec / l2tp / sstp / openvpn / gre / pppoe
    name: str
    is_up: bool
    peer: str | None = None
    last_handshake_seconds_ago: int | None = None
    uptime_seconds: int | None = None


class NetworkDeviceProvider(ABC):
    """One instance = one connection to one device."""

    def __init__(self, host: str, username: str, password: str, port: int | None = None, use_tls: bool = False):
        self.host = host
        self.username = username
        self.password = password
        self.port = port
        self.use_tls = use_tls

    @abstractmethod
    def connect(self) -> None:
        ...

    @abstractmethod
    def disconnect(self) -> None:
        ...

    @abstractmethod
    def test_connection(self) -> bool:
        ...

    @abstractmethod
    def get_identity(self) -> dict[str, Any]:
        """Vendor/model/serial/os-version for inventory (section 4)."""

    @abstractmethod
    def get_system_info(self) -> SystemInfo:
        """CPU/RAM/disk/temp/uptime (section 6)."""

    @abstractmethod
    def get_interfaces(self) -> list[InterfaceInfo]:
        """Per-interface stats (section 7)."""

    @abstractmethod
    def get_dhcp_pools(self) -> list[DhcpPoolInfo]:
        """DHCP pool usage (section 9)."""

    @abstractmethod
    def get_routes(self) -> list[RouteInfo]:
        """Static/dynamic routes (section 10)."""

    @abstractmethod
    def get_vpn_tunnels(self) -> list[VpnTunnelInfo]:
        """VPN tunnel status (section 11)."""

    @abstractmethod
    def export_config(self) -> str:
        """Raw configuration export text, for backup (section 20)."""
