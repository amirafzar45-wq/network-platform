import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.deps import require_role, get_current_user
from app.database import get_db
from app.models.audit import AuditLog
from app.models.device import Device, InterfaceSample, DhcpPoolSample
from app.models.user import User, UserRole
from app.schemas.device import (
    DeviceCreate, DeviceOut, InterfaceOut, DhcpPoolOut, DiscoveryRequest, DiscoveredHost
)
from app.services.backup_service import backup_device_config
from app.services.device_service import register_device, network_health_summary
from app.services.discovery_service import discover_subnet
from app.services.health_service import poll_device

router = APIRouter(prefix="/api", tags=["devices"])


@router.post("/discovery/scan", response_model=list[DiscoveredHost])
def scan_network(
    payload: DiscoveryRequest,
    _: User = Depends(require_role(UserRole.NETWORK_ENGINEER)),
):
    return discover_subnet(payload.subnet)


@router.post("/devices", response_model=DeviceOut)
def create_device(
    payload: DeviceCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(UserRole.NETWORK_ENGINEER)),
):
    device = register_device(db, payload)
    db.add(AuditLog(user_id=current_user.id, action="device_added", device_id=device.id, detail=device.ip_address))
    db.commit()
    return device


@router.get("/devices", response_model=list[DeviceOut])
def list_devices(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return db.query(Device).order_by(Device.name).all()


@router.get("/devices/{device_id}", response_model=DeviceOut)
def get_device(device_id: uuid.UUID, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    device = db.query(Device).filter(Device.id == device_id).first()
    if not device:
        raise HTTPException(status_code=404, detail="Device not found")
    return device


@router.post("/devices/{device_id}/poll", response_model=dict)
def poll_device_now(
    device_id: uuid.UUID,
    db: Session = Depends(get_db),
    _: User = Depends(require_role(UserRole.NETWORK_ENGINEER)),
):
    device = db.query(Device).filter(Device.id == device_id).first()
    if not device:
        raise HTTPException(status_code=404, detail="Device not found")
    sample = poll_device(db, device)
    if not sample:
        raise HTTPException(status_code=502, detail="Could not reach or read device")
    return {"status": "ok", "health_score": device.health_score}


@router.get("/devices/{device_id}/interfaces", response_model=list[InterfaceOut])
def get_device_interfaces(device_id: uuid.UUID, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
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


@router.get("/devices/{device_id}/dhcp", response_model=list[DhcpPoolOut])
def get_device_dhcp(device_id: uuid.UUID, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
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


@router.post("/devices/{device_id}/backup", response_model=dict)
def backup_device(
    device_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(UserRole.NETWORK_ENGINEER)),
):
    device = db.query(Device).filter(Device.id == device_id).first()
    if not device:
        raise HTTPException(status_code=404, detail="Device not found")
    backup = backup_device_config(db, device)
    if not backup:
        raise HTTPException(status_code=502, detail="Backup failed")
    db.add(AuditLog(user_id=current_user.id, action="config_backup", device_id=device.id))
    db.commit()
    return {"status": "ok", "backup_id": str(backup.id), "taken_at": backup.taken_at}


@router.get("/network/health", response_model=dict)
def get_network_health(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return network_health_summary(db)
