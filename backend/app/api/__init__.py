from fastapi import APIRouter

from .alerts import router as alerts_router
from .auth import router as auth_router
from .assessments import router as assessments_router
from .dashboard import router as dashboard_router
from .documents import router as documents_router
from .audit import router as audit_router
from .catalogue import router as catalogue_router
from .patients import router as patients_router
from .pharmacy import router as pharmacy_router
from .portal import router as portal_router
from .prescriptions import queue_router as prescription_queue_router, router as prescriptions_router
from .medications import router as medications_router
from .medication_intelligence import router as medication_intelligence_router
from .monitoring import router as monitoring_router
from .observability import router as observability_router
from .organization import router as organization_router
from .reconciliation import consolidated_router as consolidated_reconciliation_router, router as reconciliation_router
from .clinical import router as clinical_router
from .clinical_intelligence import router as clinical_intelligence_router
from .roles import router as roles_router
from .workqueue import router as workqueue_router

router = APIRouter()
router.include_router(auth_router)
router.include_router(patients_router)
router.include_router(pharmacy_router)
router.include_router(portal_router)
router.include_router(medications_router)
router.include_router(medication_intelligence_router)
router.include_router(monitoring_router)
router.include_router(observability_router)
router.include_router(catalogue_router)
router.include_router(reconciliation_router)
router.include_router(consolidated_reconciliation_router)
router.include_router(clinical_router)
router.include_router(clinical_intelligence_router)
router.include_router(assessments_router)
router.include_router(alerts_router)
router.include_router(dashboard_router)
router.include_router(documents_router)
router.include_router(prescriptions_router)
router.include_router(prescription_queue_router)
router.include_router(audit_router)
router.include_router(organization_router)
router.include_router(roles_router)
router.include_router(workqueue_router)
