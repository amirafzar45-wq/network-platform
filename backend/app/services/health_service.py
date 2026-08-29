"""
Polls one managed device through its vendor provider and stores samples
(sections 6, 7, 9, 10, 11). Also computes a simple per-device Health Score
(section 16) as a weighted combination of the sub-system signals we have
in V0.1: CPU, memory, interface errors/drops, and DHCP pool pressure.
"""

from datetime import datetime

from sqlalchemy.orm import Session

from app.core.crypto import decrypt_secret
from app.models.device import (
    Device, DeviceStatus, DeviceMetricSample, InterfaceSample, DhcpPoolSample
)
from app.providers.factory import get_provider


def poll_device(db: Session, device: Device) -> DeviceMetricSample | None:
    if not device.is_managed or not device.api_password_encrypted:
        return None

    password = decrypt_secret(device.api_password_encrypted)
    provider = get_provider(device, password)

    try:
        provider.connect()
        if not provider.test_connection():
            _mark_offline(db, device)
            return None

        system_info = provider.get_system_info()
        interfaces = provider.get_interfaces()
        dhcp_pools = provider.get_dhcp_pools()

    except NotImplementedError:
        return None
    except Exception:
        _mark_offline(db, device)
        return None
    finally:
        provider.disconnect()

    now = datetime.utcnow()

    metric = DeviceMetricSample(
        device_id=device.id,
        timestamp=now,
        cpu_percent=system_info.cpu_percent,
        memory_percent=system_info.memory_percent,
        disk_percent=system_info.disk_percent,
        temperature_c=system_info.temperature_c,
        voltage=system_info.voltage,
        uptime_seconds=system_info.uptime_seconds,
    )
    db.add(metric)

    for iface in interfaces:
        db.add(InterfaceSample(
            device_id=device.id,
            timestamp=now,
            interface_name=iface.name,
            is_up=iface.is_up,
            rx_bps=iface.rx_bps,
            tx_bps=iface.tx_bps,
            rx_packets=iface.rx_packets,
            tx_packets=iface.tx_packets,
            rx_errors=iface.rx_errors,
            tx_errors=iface.tx_errors,
            rx_drops=iface.rx_drops,
            tx_drops=iface.tx_drops,
            utilization_percent=iface.utilization_percent,
            speed_mbps=iface.speed_mbps,
            duplex=iface.duplex,
        ))

    for pool in dhcp_pools:
        db.add(DhcpPoolSample(
            device_id=device.id,
            timestamp=now,
            pool_name=pool.name,
            network_cidr=pool.network_cidr,
            total_addresses=pool.total_addresses,
            used_addresses=pool.used_addresses,
            used_percent=pool.used_percent,
        ))

    device.status = DeviceStatus.ONLINE
    device.uptime_seconds = system_info.uptime_seconds
    device.last_seen_at = now
    device.health_score = _compute_health_score(system_info, interfaces, dhcp_pools)

    db.commit()
    db.refresh(metric)
    return metric


def _mark_offline(db: Session, device: Device) -> None:
    device.status = DeviceStatus.OFFLINE
    device.health_score = 0.0
    db.commit()


def _compute_health_score(system_info, interfaces, dhcp_pools) -> float:
    score = 100.0

    if system_info.cpu_percent is not None:
        if system_info.cpu_percent > 90:
            score -= 25
        elif system_info.cpu_percent > 75:
            score -= 10

    if system_info.memory_percent is not None:
        if system_info.memory_percent > 90:
            score -= 20
        elif system_info.memory_percent > 75:
            score -= 8

    down_interfaces = [i for i in interfaces if not i.is_up]
    score -= min(len(down_interfaces) * 5, 20)

    error_heavy = [i for i in interfaces if (i.rx_errors or 0) + (i.tx_errors or 0) > 0]
    score -= min(len(error_heavy) * 3, 15)

    for pool in dhcp_pools:
        if pool.used_percent is not None and pool.used_percent > 90:
            score -= 10
        elif pool.used_percent is not None and pool.used_percent > 80:
            score -= 5

    return round(max(score, 0.0), 1)
