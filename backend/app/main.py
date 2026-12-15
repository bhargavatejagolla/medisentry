from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .api import router as api_router
from .auth.dependencies import get_current_user
from .auth.schemas import AuthenticatedUser
from .core.config import get_settings
from .core.security_middleware import SecurityAndObservabilityMiddleware
from .db.session import get_db
from .prescriptions.worker import start_prescription_worker, stop_prescription_worker
from .services.assessment_service import get_reference
from .services.monitoring_worker import start_monitoring_worker, stop_monitoring_worker


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    # Schema changes are applied explicitly through Alembic before startup.
    start_monitoring_worker()
    start_prescription_worker()
    try:
        yield
    finally:
        await stop_prescription_worker()
        await stop_monitoring_worker()


app = FastAPI(
    title="MediSentry API",
    version="0.2.0",
    description="Medication safety engine — HC-04",
    lifespan=lifespan,
)

settings = get_settings()
app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=settings.allowed_hosts,
)
app.add_middleware(SecurityAndObservabilityMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, _exc: Exception) -> JSONResponse:
    req_id = getattr(request.state, "request_id", None)
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error", "request_id": req_id},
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
            raise HTTPException(status_code=503, detail="Database unavailable") from exc
    return {"status": "ok", "dialect": dialect, "database": str(db_name)}
