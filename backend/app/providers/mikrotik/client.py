"""
MikroTik / RouterOS provider, built on top of the RouterOS API (librouteros).

Docs: https://help.mikrotik.com/docs/display/ROS/API
V0.1 focuses on: system resources, interfaces, DHCP pools, routes, basic VPN
(WireGuard/IPsec status), and config export for backup.
"""

import time
from typing import Any

from librouteros import connect
from librouteros.exceptions import LibRouterosError

from app.providers.base.provider import (
    NetworkDeviceProvider,
    SystemInfo,
    InterfaceInfo,
    DhcpPoolInfo,
    RouteInfo,
    VpnTunnelInfo,
)


def _to_bool(value: Any) -> bool:
    return str(value).lower() in ("true", "yes", "1")


class MikroTikProvider(NetworkDeviceProvider):
    def __init__(self, host: str, username: str, password: str, port: int | None = None, use_tls: bool = False):
        super().__init__(host, username, password, port or 8728, use_tls)
        self._api = None
        # keep last interface byte counters to compute bps between polls
        self._last_if_counters: dict[str, tuple[float, int, int]] = {}

    def connect(self) -> None:
        self._api = connect(
            host=self.host,
            username=self.username,
            password=self.password,
            port=self.port,
        )

    def disconnect(self) -> None:
        if self._api is not None:
            try:
                self._api.close()
            except Exception:
                pass
            self._api = None

    def test_connection(self) -> bool:
        try:
            if self._api is None:
                self.connect()
            list(self._api.path("/system/identity"))
            return True
        except LibRouterosError:
            return False
        except Exception:
            return False

    def get_identity(self) -> dict[str, Any]:
        identity = list(self._api.path("/system/identity"))
        resource = list(self._api.path("/system/resource"))[0]
        routerboard = list(self._api.path("/system/routerboard"))
        rb = routerboard[0] if routerboard else {}
        return {
            "name": identity[0].get("name") if identity else self.host,
            "model": resource.get("board-name"),
            "os_version": resource.get("version"),
            "architecture": resource.get("architecture-name"),
            "serial_number": rb.get("serial-number"),
            "firmware": rb.get("current-firmware"),
        }

    def get_system_info(self) -> SystemInfo:
        resource = list(self._api.path("/system/resource"))[0]

        health = {}
        try:
            health_rows = list(self._api.path("/system/health"))
            for row in health_rows:
                if "name" in row and "value" in row:
                    health[row["name"]] = row["value"]
        except Exception:
            pass  # not all boards expose /system/health the same way

        total_mem = resource.get("total-memory") or 0
        free_mem = resource.get("free-memory") or 0
        mem_percent = None
        if total_mem:
            mem_percent = round((1 - (free_mem / total_mem)) * 100, 1)

        total_hdd = resource.get("total-hdd-space") or 0
        free_hdd = resource.get("free-hdd-space") or 0
        disk_percent = None
        if total_hdd:
            disk_percent = round((1 - (free_hdd / total_hdd)) * 100, 1)

        return SystemInfo(
            cpu_percent=float(resource.get("cpu-load", 0)),
            memory_percent=mem_percent,
            disk_percent=disk_percent,
            temperature_c=_safe_float(health.get("temperature")),
            voltage=_safe_float(health.get("voltage")),
            uptime_seconds=_parse_ros_uptime(resource.get("uptime", "0s")),
            board_name=resource.get("board-name"),
            architecture=resource.get("architecture-name"),
            os_version=resource.get("version"),
            raw=resource,
        )

    def get_interfaces(self) -> list[InterfaceInfo]:
        rows = list(self._api.path("/interface"))
        now = time.time()
        results = []
        for row in rows:
            name = row.get("name")
            rx_bytes = int(row.get("rx-byte", 0))
            tx_bytes = int(row.get("tx-byte", 0))

            rx_bps = tx_bps = None
            prev = self._last_if_counters.get(name)
            if prev:
                prev_t, prev_rx, prev_tx = prev
                dt = max(now - prev_t, 1e-6)
                rx_bps = max((rx_bytes - prev_rx) * 8 / dt, 0)
                tx_bps = max((tx_bytes - prev_tx) * 8 / dt, 0)
            self._last_if_counters[name] = (now, rx_bytes, tx_bytes)

            speed_mbps = _parse_ros_speed(row.get("rate") or row.get("speed"))
            utilization = None
            if speed_mbps and rx_bps is not None and tx_bps is not None:
                used = max(rx_bps, tx_bps) / 1_000_000
                utilization = round(min(used / speed_mbps * 100, 100), 1)

            results.append(
                InterfaceInfo(
                    name=name,
                    is_up=not _to_bool(row.get("disabled", "false")) and _to_bool(row.get("running", "true")),
                    rx_bps=rx_bps,
                    tx_bps=tx_bps,
                    rx_packets=int(row.get("rx-packet", 0)) if "rx-packet" in row else None,
                    tx_packets=int(row.get("tx-packet", 0)) if "tx-packet" in row else None,
                    rx_errors=int(row.get("rx-error", 0)) if "rx-error" in row else None,
                    tx_errors=int(row.get("tx-error", 0)) if "tx-error" in row else None,
                    rx_drops=int(row.get("rx-drop", 0)) if "rx-drop" in row else None,
                    tx_drops=int(row.get("tx-drop", 0)) if "tx-drop" in row else None,
                    speed_mbps=speed_mbps,
                    duplex=row.get("full-duplex"),
                    utilization_percent=utilization,
                )
            )
        return results

    def get_dhcp_pools(self) -> list[DhcpPoolInfo]:
        pools = list(self._api.path("/ip/pool"))
        leases = list(self._api.path("/ip/dhcp-server/lease"))

        results = []
        for pool in pools:
            name = pool.get("name")
            ranges = pool.get("ranges", "")
            total = _count_pool_addresses(ranges)
            used = sum(1 for lease in leases if lease.get("status") == "bound" and _ip_in_ranges(lease.get("address", ""), ranges))
            used_percent = round((used / total) * 100, 1) if total else None
            results.append(
                DhcpPoolInfo(
                    name=name,
                    network_cidr=ranges,
                    total_addresses=total,
                    used_addresses=used,
                    used_percent=used_percent,
                )
            )
        return results

    def get_routes(self) -> list[RouteInfo]:
        rows = list(self._api.path("/ip/route"))
        results = []
        for row in rows:
            results.append(
                RouteInfo(
                    destination=row.get("dst-address", ""),
                    gateway=row.get("gateway"),
                    distance=int(row.get("distance", 0)) if row.get("distance") else None,
                    active=_to_bool(row.get("active", "false")),
                    dynamic=_to_bool(row.get("dynamic", "false")),
                )
            )
        return results

    def get_vpn_tunnels(self) -> list[VpnTunnelInfo]:
        results = []

        # WireGuard peers
        try:
            for peer in self._api.path("/interface/wireguard/peers"):
                last_handshake = peer.get("last-handshake")
                results.append(
                    VpnTunnelInfo(
                        kind="wireguard",
                        name=peer.get("interface", "wireguard"),
                        is_up=last_handshake not in (None, "", "never"),
                        peer=peer.get("public-key", "")[:12],
                        last_handshake_seconds_ago=_parse_ros_uptime(last_handshake) if last_handshake and last_handshake != "never" else None,
                    )
                )
        except Exception:
            pass

        # IPsec active peers
        try:
            for peer in self._api.path("/ip/ipsec/active-peers"):
                results.append(
                    VpnTunnelInfo(
                        kind="ipsec",
                        name=peer.get("id", "ipsec"),
                        is_up=True,  # presence in active-peers implies phase1 is up
                        peer=peer.get("remote-address"),
                        uptime_seconds=_parse_ros_uptime(peer.get("uptime", "0s")),
                    )
                )
        except Exception:
            pass

        # PPP active sessions (covers L2TP/PPTP/SSTP/OpenVPN server side)
        try:
            for sess in self._api.path("/ppp/active"):
                results.append(
                    VpnTunnelInfo(
                        kind=sess.get("service", "ppp"),
                        name=sess.get("name", "ppp-session"),
                        is_up=True,
                        peer=sess.get("address"),
                        uptime_seconds=_parse_ros_uptime(sess.get("uptime", "0s")),
                    )
                )
        except Exception:
            pass

        return results

    def export_config(self) -> str:
        # /export returns the config as text via the "file" print in most librouteros setups;
        # simplest reliable approach: use the export command and read back the generated file.
        export_cmd = self._api.path("/export")
        list(export_cmd)  # triggers export to a temp file on the router in some versions

        # Fallback approach commonly used with librouteros: request compact export via /system/script
        # For V0.1 we pull key sections manually if a full text export isn't retrievable this way.
        sections = {
            "identity": list(self._api.path("/system/identity")),
            "interfaces": list(self._api.path("/interface")),
            "ip_address": list(self._api.path("/ip/address")),
            "routes": list(self._api.path("/ip/route")),
            "firewall_filter": list(self._api.path("/ip/firewall/filter")),
            "firewall_nat": list(self._api.path("/ip/firewall/nat")),
            "dhcp_server": list(self._api.path("/ip/dhcp-server")),
        }
        return _render_config_snapshot(sections)


def _safe_float(value) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _parse_ros_uptime(value: str) -> int | None:
    """Parses RouterOS style durations like '1w2d3h4m5s' into seconds."""
    if not value:
        return None
    units = {"w": 604800, "d": 86400, "h": 3600, "m": 60, "s": 1}
    total = 0
    num = ""
    for ch in str(value):
        if ch.isdigit():
            num += ch
        elif ch in units and num:
            total += int(num) * units[ch]
            num = ""
    return total or None


def _parse_ros_speed(value) -> float | None:
    """Parses '1Gbps' / '100Mbps' style speed strings into Mbps."""
    if not value:
        return None
    value = str(value).lower()
    try:
        if "gbps" in value:
            return float(value.replace("gbps", "")) * 1000
        if "mbps" in value:
            return float(value.replace("mbps", ""))
    except ValueError:
        return None
    return None


def _count_pool_addresses(ranges: str) -> int:
    total = 0
    for part in ranges.split(","):
        part = part.strip()
        if "-" in part:
            start, end = part.split("-")
            total += _ip_to_int(end) - _ip_to_int(start) + 1
    return total


def _ip_to_int(ip: str) -> int:
    octets = [int(o) for o in ip.strip().split(".")]
    return (octets[0] << 24) + (octets[1] << 16) + (octets[2] << 8) + octets[3]


def _ip_in_ranges(ip: str, ranges: str) -> bool:
    if not ip:
        return False
    try:
        ip_int = _ip_to_int(ip)
    except (ValueError, IndexError):
        return False
    for part in ranges.split(","):
        part = part.strip()
        if "-" in part:
            start, end = part.split("-")
            if _ip_to_int(start) <= ip_int <= _ip_to_int(end):
                return True
    return False


def _render_config_snapshot(sections: dict[str, list]) -> str:
    lines = ["# MikroTik configuration snapshot (V0.1 partial export)"]
    for section, rows in sections.items():
        lines.append(f"\n## {section}")
        for row in rows:
            lines.append(str(row))
    return "\n".join(lines)
