from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session

from .api import router as api_router
from .auth.dependencies import get_current_user
from .auth.schemas import AuthenticatedUser
from .core.config import get_settings
from .db.session import get_db
from .services.assessment_service import get_reference
from .services.monitoring_worker import start_monitoring_worker, stop_monitoring_worker


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    # Schema changes are applied explicitly through Alembic before startup.
    start_monitoring_worker()
    try:
        yield
    finally:
        await stop_monitoring_worker()


app = FastAPI(
    title="MediSentry API",
    version="0.2.0",
    description="Medication safety engine — HC-04",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, dependencies=[Depends(get_current_user)])


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "reference_version": get_reference().version}


@app.get("/health/db")
def health_db(_user: AuthenticatedUser = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, str]:
    try:
        db_name = db.execute(text("SELECT current_database()")).scalar()
        dialect = "postgresql"
    except Exception:
        try:
            db.execute(text("SELECT 1"))
            db_name = "sqlite"
            dialect = "sqlite"
        except Exception as exc:
            raise HTTPException(status_code=503, detail=f"DB unavailable: {exc}") from exc
    return {"status": "ok", "dialect": dialect, "database": str(db_name)}
