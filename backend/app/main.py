from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import auth, devices, alerts
from app.database import Base, engine
from app import models  # noqa: F401  (ensures all models are registered before create_all)

app = FastAPI(title="Network Health Platform", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def on_startup():
    # V0.1 uses create_all for simplicity; move to Alembic migrations before production use.
    Base.metadata.create_all(bind=engine)


@app.get("/api/health")
def health_check():
    return {"status": "ok"}


app.include_router(auth.router)
app.include_router(devices.router)
app.include_router(alerts.router)
