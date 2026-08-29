from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.database import get_db
from app.models.alert import Alert, Incident
from app.models.user import User
from app.schemas.alert import AlertOut, IncidentOut

router = APIRouter(prefix="/api", tags=["alerts"])


@router.get("/alerts", response_model=list[AlertOut])
def list_alerts(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return db.query(Alert).order_by(Alert.triggered_at.desc()).limit(200).all()


@router.get("/incidents", response_model=list[IncidentOut])
def list_incidents(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return db.query(Incident).order_by(Incident.opened_at.desc()).limit(100).all()
