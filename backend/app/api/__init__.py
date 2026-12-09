from fastapi import APIRouter

from .alerts import router as alerts_router
from .assessments import router as assessments_router
from .patients import router as patients_router

router = APIRouter()
router.include_router(patients_router)
router.include_router(assessments_router)
router.include_router(alerts_router)
