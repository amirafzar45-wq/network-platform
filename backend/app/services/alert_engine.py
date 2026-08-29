"""
Alert engine (section 17) + basic correlation into incidents (section 18).

V0.1 rules are intentionally simple thresholds evaluated against the latest
sample per device. Correlation groups any alerts opened for the same device
within a short window into a single Incident instead of firing them separately.
"""

from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.models.alert import Alert, Incident, Severity, AlertStatus
from app.models.device import Device, DeviceMetricSample, InterfaceSample, DhcpPoolSample, DeviceStatus
from app.services.notification.telegram import send_telegram_message, format_alert_message

CORRELATION_WINDOW_MINUTES = 10

# rule_name -> (severity, threshold description used purely for messages)
RULES = {
    "cpu_high_critical": Severity.CRITICAL,
    "cpu_high_warning": Severity.WARNING,
    "memory_high_critical": Severity.CRITICAL,
    "memory_high_warning": Severity.WARNING,
    "interface_down": Severity.CRITICAL,
    "packet_loss_high": Severity.WARNING,
    "dhcp_pool_high": Severity.WARNING,
    "dhcp_pool_critical": Severity.CRITICAL,
    "device_offline": Severity.CRITICAL,
}


def evaluate_device(db: Session, device: Device) -> list[Alert]:
    new_alerts: list[Alert] = []

    if device.status == DeviceStatus.OFFLINE:
        new_alerts += _maybe_fire(db, device, "device_offline",
                                   f"دستگاه {device.name} ({device.ip_address}) پاسخ نمی‌دهد.")
        _correlate_and_notify(db, device)
        return new_alerts

    latest_metric = (
        db.query(DeviceMetricSample)
        .filter(DeviceMetricSample.device_id == device.id)
        .order_by(DeviceMetricSample.timestamp.desc())
        .first()
    )
    if latest_metric:
        if latest_metric.cpu_percent is not None:
            if latest_metric.cpu_percent > 90:
                new_alerts += _maybe_fire(db, device, "cpu_high_critical",
                                           f"CPU {device.name}: {latest_metric.cpu_percent}% (> 90%)")
            elif latest_metric.cpu_percent > 75:
                new_alerts += _maybe_fire(db, device, "cpu_high_warning",
                                           f"CPU {device.name}: {latest_metric.cpu_percent}% (> 75%)")

        if latest_metric.memory_percent is not None:
            if latest_metric.memory_percent > 90:
                new_alerts += _maybe_fire(db, device, "memory_high_critical",
                                           f"RAM {device.name}: {latest_metric.memory_percent}% (> 90%)")
            elif latest_metric.memory_percent > 75:
                new_alerts += _maybe_fire(db, device, "memory_high_warning",
                                           f"RAM {device.name}: {latest_metric.memory_percent}% (> 75%)")

        if latest_metric.wan_packet_loss_percent is not None and latest_metric.wan_packet_loss_percent > 5:
            new_alerts += _maybe_fire(db, device, "packet_loss_high",
                                       f"WAN Packet Loss {device.name}: {latest_metric.wan_packet_loss_percent}%")

    latest_interfaces = _latest_interface_samples(db, device.id)
    for iface in latest_interfaces:
        if not iface.is_up:
            new_alerts += _maybe_fire(db, device, "interface_down",
                                       f"Interface {iface.interface_name} روی {device.name} قطع شده است.")

    latest_pools = _latest_dhcp_samples(db, device.id)
    for pool in latest_pools:
        if pool.used_percent is not None:
            if pool.used_percent > 90:
                new_alerts += _maybe_fire(db, device, "dhcp_pool_critical",
                                           f"DHCP Pool {pool.pool_name} روی {device.name}: {pool.used_percent}%")
            elif pool.used_percent > 80:
                new_alerts += _maybe_fire(db, device, "dhcp_pool_high",
                                           f"DHCP Pool {pool.pool_name} روی {device.name}: {pool.used_percent}%")

    if new_alerts:
        _correlate_and_notify(db, device)

    return new_alerts


def _maybe_fire(db: Session, device: Device, rule_name: str, message: str) -> list[Alert]:
    """Avoid duplicate open alerts for the same rule on the same device."""
    existing = (
        db.query(Alert)
        .filter(Alert.device_id == device.id, Alert.rule_name == rule_name, Alert.status == AlertStatus.OPEN)
        .first()
    )
    if existing:
        return []

    alert = Alert(
        device_id=device.id,
        rule_name=rule_name,
        severity=RULES[rule_name],
        message=message,
    )
    db.add(alert)
    db.commit()
    db.refresh(alert)
    return [alert]


def _latest_interface_samples(db: Session, device_id) -> list[InterfaceSample]:
    latest_ts = (
        db.query(InterfaceSample.timestamp)
        .filter(InterfaceSample.device_id == device_id)
        .order_by(InterfaceSample.timestamp.desc())
        .first()
    )
    if not latest_ts:
        return []
    return (
        db.query(InterfaceSample)
        .filter(InterfaceSample.device_id == device_id, InterfaceSample.timestamp == latest_ts[0])
        .all()
    )


def _latest_dhcp_samples(db: Session, device_id) -> list[DhcpPoolSample]:
    latest_ts = (
        db.query(DhcpPoolSample.timestamp)
        .filter(DhcpPoolSample.device_id == device_id)
        .order_by(DhcpPoolSample.timestamp.desc())
        .first()
    )
    if not latest_ts:
        return []
    return (
        db.query(DhcpPoolSample)
        .filter(DhcpPoolSample.device_id == device_id, DhcpPoolSample.timestamp == latest_ts[0])
        .all()
    )


def _correlate_and_notify(db: Session, device: Device) -> None:
    """
    Groups this device's recent un-notified open alerts into a single Incident
    (section 18) instead of sending N separate notifications, and sends one
    Telegram message per new incident/alert batch.
    """
    window_start = datetime.utcnow() - timedelta(minutes=CORRELATION_WINDOW_MINUTES)
    pending_alerts = (
        db.query(Alert)
        .filter(
            Alert.device_id == device.id,
            Alert.status == AlertStatus.OPEN,
            Alert.notified.is_(False),
            Alert.triggered_at >= window_start,
        )
        .all()
    )
    if not pending_alerts:
        return

    highest_severity = Severity.WARNING
    if any(a.severity == Severity.CRITICAL for a in pending_alerts):
        highest_severity = Severity.CRITICAL

    incident = Incident(
        title=f"{device.name} — {len(pending_alerts)} مورد هشدار همبسته",
        probable_cause=_guess_probable_cause(pending_alerts),
        severity=highest_severity,
    )
    db.add(incident)
    db.flush()

    lines = [a.message for a in pending_alerts]
    for alert in pending_alerts:
        alert.incident_id = incident.id
        alert.notified = True

    db.commit()

    text = format_alert_message(
        rule_name=", ".join(sorted({a.rule_name for a in pending_alerts})),
        severity=highest_severity.value,
        device_name=device.name,
        message="\n".join(f"• {line}" for line in lines) + (
            f"\n\nProbable cause: {incident.probable_cause}" if incident.probable_cause else ""
        ),
    )
    send_telegram_message(text)


def _guess_probable_cause(alerts: list[Alert]) -> str | None:
    rule_names = {a.rule_name for a in alerts}
    if "device_offline" in rule_names:
        return "دستگاه از دسترس خارج شده — احتمال قطعی برق، لینک یا کرش سیستم."
    if "interface_down" in rule_names and "packet_loss_high" in rule_names:
        return "مشکل احتمالی در لینک WAN یا اینترفیس فیزیکی."
    if {"cpu_high_critical", "cpu_high_warning"} & rule_names:
        return "بار پردازشی بالا — بررسی پردازش‌های فعال یا حملات احتمالی."
    if {"dhcp_pool_high", "dhcp_pool_critical"} & rule_names:
        return "استخر DHCP رو به اتمام است — نیاز به افزایش Range یا بررسی دستگاه‌های اضافه."
    return None
