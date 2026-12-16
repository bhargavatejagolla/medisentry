from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any, Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Request, UploadFile, status
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth.dependencies import get_current_user
from ..auth.schemas import AuthenticatedUser
from ..authorization.patient_access import patient_access_exists
from ..authorization.permissions import (
    AuthorizationContext,
    bind_rls_context,
    bind_rls_identity,
    require_permission,
)
from ..db.models import (
    AlertRow,
    AssessmentRow,
    ClinicalObservationRow,
    AuditEventRow,
    OperationalNotificationRow,
    OrganizationAccessRequestRow,
    OrganizationMembershipRow,
    OrganizationRow,
    PatientAllergyRow,
    PatientConditionRow,
    PatientDocumentRow,
    PatientMedicationRow,
    PatientRow,
    PatientUserLinkRow,
    PermissionRow,
    PrescriptionProcessingJobRow,
    PrescriptionExtractionRow,
    PrescriptionMedicationDraftRow,
    PrescriptionPageRow,
    PrescriptionVerificationRow,
    ProfileRow,
    RolePermissionRow,
)
from ..db.session import get_db
from ..storage.service import upload_linked_patient_document

router = APIRouter(prefix="/portal", tags=["patient portal"])


class PatientCorrectionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    medication_name: str = Field(min_length=1, max_length=255)
    message: str = Field(min_length=3, max_length=1000)


class PatientReportedConditionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=255)
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Condition name cannot be blank.")
        return cleaned


class PatientReportedAllergyCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    substance: str = Field(min_length=1, max_length=255)
    reaction: str | None = Field(default=None, max_length=1000)
    severity: Literal["mild", "moderate", "severe", "unknown"] = "unknown"
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("substance")
    @classmethod
    def clean_substance(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Allergen or substance cannot be blank.")
        return cleaned


class PatientReportedObservationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    observation_type: Literal["weight", "height", "blood_pressure", "heart_rate", "temperature", "bmi", "pregnancy_status", "other"]
    value_numeric: float | None = None
    value_text: str | None = Field(default=None, max_length=500)
    unit: str | None = Field(default=None, max_length=64)
    observed_at: datetime
    notes: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def validate_value(self) -> "PatientReportedObservationCreate":
        if (self.value_numeric is None) == (self.value_text is None):
            raise ValueError("Provide exactly one numeric or text observation value.")
        if self.observation_type in {"pregnancy_status", "blood_pressure"} and self.value_text is None:
            raise ValueError("This observation type must be supplied as text.")
        if self.observation_type not in {"pregnancy_status", "blood_pressure", "other"} and self.value_numeric is None:
            raise ValueError("This observation type requires a numeric value.")
        if self.value_numeric is not None and self.value_numeric <= 0:
            raise ValueError("Measurement values must be greater than zero.")
        if self.observed_at.tzinfo is not None and self.observed_at > datetime.now(UTC):
            raise ValueError("Observation date cannot be in the future.")
        if self.value_text is not None and not self.value_text.strip():
            raise ValueError("Text observation value cannot be blank.")
        return self


class LinkPatientUserRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(min_length=3, max_length=255)


class AccessRequestCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    organization_id: str = Field(min_length=1, max_length=64)
    request_type: Literal["patient_link", "staff_clinician", "staff_pharmacist"]
    patient_display_name: str | None = Field(default=None, max_length=255)
    patient_dob: str | None = Field(default=None, max_length=32)
    note: str | None = Field(default=None, max_length=1000)


def _require_verified_patient_link(
    db: Session, user: AuthenticatedUser, patient_id: str
) -> PatientUserLinkRow:
    bind_rls_identity(db, user.id)
    link = db.scalar(
        select(PatientUserLinkRow).where(
            PatientUserLinkRow.user_id == str(user.id),
            PatientUserLinkRow.patient_id == patient_id,
            PatientUserLinkRow.verification_status == "verified",
            PatientUserLinkRow.revoked_at.is_(None),
        )
    )
    if link is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Verified patient record link required.",
        )
    return link


@router.get("/me")
def get_my_linked_patients(
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    bind_rls_identity(db, user.id)
    rows = db.execute(
        select(PatientUserLinkRow, PatientRow, OrganizationRow)
        .join(PatientRow, PatientRow.id == PatientUserLinkRow.patient_id)
        .join(OrganizationRow, OrganizationRow.id == PatientUserLinkRow.organization_id)
        .where(
            PatientUserLinkRow.user_id == str(user.id),
            PatientUserLinkRow.verification_status == "verified",
            PatientUserLinkRow.revoked_at.is_(None),
            PatientRow.archived_at.is_(None),
        )
    ).all()
    return [
        {
            "link_id": link.id,
            "patient_id": pat.id,
            "display_name": pat.display_name,
            "organization_id": org.id,
            "organization_name": org.name,
            "verified_at": link.verified_at.isoformat() if link.verified_at else None,
        }
        for link, pat, org in rows
    ]


@router.get("/organizations")
def list_onboarding_organizations(
    _user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, str]]:
    orgs = db.scalars(
        select(OrganizationRow)
        .where(OrganizationRow.status == "active")
        .order_by(OrganizationRow.name)
    ).all()
    return [{"id": str(o.id), "name": o.name, "slug": o.slug} for o in orgs]


@router.get("/access-requests")
def list_my_access_requests(
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    bind_rls_identity(db, user.id)
    rows = db.execute(
        select(OrganizationAccessRequestRow, OrganizationRow.name)
        .join(OrganizationRow, OrganizationRow.id == OrganizationAccessRequestRow.organization_id)
        .where(OrganizationAccessRequestRow.requester_user_id == str(user.id))
        .order_by(OrganizationAccessRequestRow.created_at.desc())
    ).all()
    return [
        {
            "id": str(req.id),
            "organization_id": str(req.organization_id),
            "organization_name": org_name,
            "request_type": req.request_type,
            "status": req.status,
            "patient_display_name": req.patient_display_name,
            "note": req.note,
            "review_note": req.review_note,
            "created_at": req.created_at.isoformat() if req.created_at else None,
        }
        for req, org_name in rows
    ]


@router.post("/access-requests", status_code=status.HTTP_201_CREATED)
def submit_access_request(
    payload: AccessRequestCreate,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    bind_rls_identity(db, user.id)
    org = db.get(OrganizationRow, payload.organization_id)
    if org is None or org.status != "active":
        raise HTTPException(status_code=404, detail="Organization not found")

    existing = db.scalar(
        select(OrganizationAccessRequestRow).where(
            OrganizationAccessRequestRow.organization_id == str(org.id),
            OrganizationAccessRequestRow.requester_user_id == str(user.id),
            OrganizationAccessRequestRow.request_type == payload.request_type,
            OrganizationAccessRequestRow.status == "pending",
        )
    )
    if existing is not None:
        return {
            "id": str(existing.id),
            "status": existing.status,
            "message": "A pending request of this type already exists for this organization.",
        }

    req = OrganizationAccessRequestRow(
        id=str(uuid4()),
        organization_id=str(org.id),
        requester_user_id=str(user.id),
        request_type=payload.request_type,
        status="pending",
        patient_display_name=payload.patient_display_name.strip() if payload.patient_display_name else None,
        patient_dob=payload.patient_dob.strip() if payload.patient_dob else None,
        note=payload.note.strip() if payload.note else None,
    )
    db.add(req)

    # Notify organization administrators (users with membership.role.assign)
    admin_ids = db.scalars(
        select(OrganizationMembershipRow.user_id)
        .join(RolePermissionRow, RolePermissionRow.role_id == OrganizationMembershipRow.role_id)
        .join(PermissionRow, PermissionRow.id == RolePermissionRow.permission_id)
        .where(
            OrganizationMembershipRow.organization_id == str(org.id),
            OrganizationMembershipRow.status == "active",
            PermissionRow.code == "membership.role.assign",
        )
    ).all()
    label_map = {
        "patient_link": "Patient onboarding / record link request",
        "staff_clinician": "Clinician access request",
        "staff_pharmacist": "Pharmacist access request",
    }
    requester_label = user.email or str(user.id)
    for admin_id in set(str(aid) for aid in admin_ids):
        db.add(
            OperationalNotificationRow(
                id=str(uuid4()),
                organization_id=str(org.id),
                recipient_user_id=admin_id,
                event_type=f"access_request_{payload.request_type}",
                title=label_map[payload.request_type],
                body=f"{requester_label} requested {payload.request_type.replace('_', ' ')} for {org.name}.",
                resource_type="organization_access_request",
                resource_id=str(req.id),
            )
        )

    db.commit()
    db.refresh(req)
    return {
        "id": str(req.id),
        "organization_id": str(org.id),
        "request_type": req.request_type,
        "status": req.status,
        "created_at": req.created_at.isoformat() if req.created_at else None,
    }


@router.get("/patients/{patient_id}")
def get_my_patient_record(
    patient_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    link = _require_verified_patient_link(db, user, patient_id)
    pat = db.get(PatientRow, link.patient_id)
    if pat is None or pat.archived_at is not None:
        raise HTTPException(status_code=404, detail="Patient record not found")

    meds = db.scalars(
        select(PatientMedicationRow)
        .where(PatientMedicationRow.patient_id == pat.id)
        .order_by(PatientMedicationRow.created_at.desc())
    ).all()
    docs = db.scalars(
        select(PatientDocumentRow)
        .where(PatientDocumentRow.patient_id == pat.id)
        .order_by(PatientDocumentRow.created_at.desc())
    ).all()
    jobs = db.scalars(
        select(PrescriptionProcessingJobRow)
        .where(PrescriptionProcessingJobRow.patient_id == pat.id)
        .order_by(PrescriptionProcessingJobRow.created_at.desc())
    ).all()
    job_by_doc = {j.document_id: j for j in jobs}

    reviewed_alerts = db.scalars(
        select(AlertRow)
        .join(AssessmentRow, AssessmentRow.id == AlertRow.assessment_id)
        .where(
            AssessmentRow.patient_id == pat.id,
            AlertRow.review_status.in_(["acknowledged", "resolved"]),
        )
        .order_by(AlertRow.reviewed_at.desc())
    ).all()

    verified_meds = [
        m for m in meds
        if m.verified is True and m.verification_status == "verified"
    ]
    unconfirmed_meds = [
        m for m in meds
        if not (m.verified is True and m.verification_status == "verified")
        and m.verification_status != "rejected"
    ]

    return {
        "patient": {
            "id": pat.id,
            "display_name": pat.display_name,
            "preferred_name": pat.preferred_name,
            "date_of_birth": pat.date_of_birth.isoformat() if pat.date_of_birth else None,
            "age": pat.age,
            "egfr": pat.egfr,
            "weight_kg": pat.weight_kg,
            "allergy_status": pat.allergy_status,
            "pregnancy_status": pat.pregnancy_status,
        },
        "medications": [
            {
                "id": m.id,
                "name": m.normalized_name or m.original_name,
                "raw_name": m.original_name,
                "dose_text": m.dose,
                "frequency": m.frequency,
                "status": m.status,
                "source": m.source,
                "verified": m.verified,
                "verification_status": m.verification_status,
                "verified_at": m.verified_at.isoformat() if m.verified_at else None,
            }
            for m in verified_meds
        ],
        "unconfirmed_medications": [
            {
                "id": m.id,
                "name": m.normalized_name or m.original_name,
                "raw_name": m.original_name,
                "dose_text": m.dose,
                "frequency": m.frequency,
                "status": m.status,
                "source": m.source,
                "verified": m.verified,
                "verification_status": m.verification_status,
            }
            for m in unconfirmed_meds
        ],
        "documents": [
            {
                "id": d.id,
                "filename": d.original_filename,
                "uploaded_at": d.created_at.isoformat() if d.created_at else None,
                "prescriber_name": d.prescriber_name,
                "prescriber_specialty": d.prescriber_specialty,
                "facility_name": d.facility_name,
                "prescription_date": d.prescription_date,
                "job_id": job_by_doc[d.id].id if d.id in job_by_doc else None,
                "processing_status": job_by_doc[d.id].status if d.id in job_by_doc else "uploaded",
            }
            for d in docs
        ],
        "reviewed_safety_notices": [
            {
                "id": a.id,
                "title": a.title,
                "severity": a.severity,
                "status": a.review_status,
                "recommended_action": a.suggested_action,
            }
            for a in reviewed_alerts
        ],
        "safeguard_notice": (
            "Decision support only · clinician decides. If your medication list is incomplete, "
            "no issue found in what was seen does not mean a medication list is safe."
        ),
    }


@router.get("/patients/{patient_id}/health-context")
def get_my_health_context(
    patient_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return only the linked patient's longitudinal health context."""
    link = _require_verified_patient_link(db, user, patient_id)
    patient = db.get(PatientRow, link.patient_id)
    if patient is None or patient.archived_at is not None:
        raise HTTPException(status_code=404, detail="Patient record not found")

    conditions = db.scalars(
        select(PatientConditionRow)
        .where(
            PatientConditionRow.patient_id == patient_id,
            PatientConditionRow.organization_id == link.organization_id,
        )
        .order_by(PatientConditionRow.recorded_at.desc())
    ).all()
    allergies = db.scalars(
        select(PatientAllergyRow)
        .where(
            PatientAllergyRow.patient_id == patient_id,
            PatientAllergyRow.organization_id == link.organization_id,
        )
        .order_by(PatientAllergyRow.recorded_at.desc())
    ).all()
    observations = db.scalars(
        select(ClinicalObservationRow)
        .where(
            ClinicalObservationRow.patient_id == patient_id,
            ClinicalObservationRow.organization_id == link.organization_id,
        )
        .order_by(ClinicalObservationRow.observed_at.desc())
        .limit(100)
    ).all()

    return {
        "patient_id": patient_id,
        "allergy_knowledge_status": patient.allergy_status,
        "conditions": [
            {
                "id": row.id, "name": row.condition_name, "clinical_status": row.clinical_status,
                "verification_status": row.verification_status, "source": row.source,
                "onset_at": row.onset_at.isoformat() if row.onset_at else None,
                "recorded_at": row.recorded_at.isoformat(), "notes": row.notes,
            } for row in conditions
        ],
        "allergies": [
            {
                "id": row.id, "substance": row.substance, "reaction": row.reaction,
                "severity": row.severity, "clinical_status": row.clinical_status,
                "verification_status": row.verification_status, "source": row.source,
                "onset_at": row.onset_at.isoformat() if row.onset_at else None,
                "recorded_at": row.recorded_at.isoformat(), "notes": row.notes,
            } for row in allergies
        ],
        "observations": [
            {
                "id": row.id, "observation_type": row.observation_type,
                "value_numeric": row.value_numeric, "value_text": row.value_text,
                "unit": row.unit, "observed_at": row.observed_at.isoformat(),
                "verification_status": row.verification_status, "source": row.source,
                "notes": row.notes,
            } for row in observations
        ],
        "safeguard_notice": "Patient-reported information is not clinically verified. Unknown allergy status does not mean no known allergies.",
    }


def _record_patient_report(
    db: Session, *, link: PatientUserLinkRow, user: AuthenticatedUser,
    patient_id: str, record_type: str, record_id: str,
) -> None:
    db.add(AuditEventRow(
        organization_id=link.organization_id,
        patient_id=patient_id,
        actor_user_id=str(user.id),
        action="patient_reported_health_context",
        target_type=record_type,
        target_id=record_id,
        details_json=json.dumps({"source": "patient_reported", "verification_status": "unconfirmed"}),
    ))


@router.post("/patients/{patient_id}/health-context/conditions", status_code=status.HTTP_201_CREATED)
def add_my_reported_condition(
    patient_id: str,
    payload: PatientReportedConditionCreate,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    link = _require_verified_patient_link(db, user, patient_id)
    patient = db.get(PatientRow, link.patient_id)
    if patient is None or patient.archived_at is not None:
        raise HTTPException(status_code=404, detail="Patient record not found")
    row = PatientConditionRow(
        organization_id=link.organization_id, patient_id=patient_id,
        condition_name=payload.name.strip(), clinical_status="active",
        verification_status="unconfirmed", source="patient_reported",
        recorded_by=str(user.id), notes=payload.notes.strip() if payload.notes else None,
    )
    db.add(row)
    db.flush()
    _record_patient_report(db, link=link, user=user, patient_id=patient_id, record_type="patient_condition", record_id=row.id)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "name": row.condition_name, "verification_status": row.verification_status, "source": row.source, "recorded_at": row.recorded_at.isoformat()}


@router.post("/patients/{patient_id}/health-context/allergies", status_code=status.HTTP_201_CREATED)
def add_my_reported_allergy(
    patient_id: str,
    payload: PatientReportedAllergyCreate,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    link = _require_verified_patient_link(db, user, patient_id)
    patient = db.get(PatientRow, link.patient_id)
    if patient is None or patient.archived_at is not None:
        raise HTTPException(status_code=404, detail="Patient record not found")
    row = PatientAllergyRow(
        organization_id=link.organization_id, patient_id=patient_id,
        substance=payload.substance.strip(), reaction=payload.reaction.strip() if payload.reaction else None,
        severity=payload.severity, clinical_status="active", verification_status="unconfirmed",
        source="patient_reported", recorded_by=str(user.id),
        notes=payload.notes.strip() if payload.notes else None,
    )
    db.add(row)
    db.flush()
    _record_patient_report(db, link=link, user=user, patient_id=patient_id, record_type="patient_allergy", record_id=row.id)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "substance": row.substance, "verification_status": row.verification_status, "source": row.source, "recorded_at": row.recorded_at.isoformat()}


@router.post("/patients/{patient_id}/health-context/observations", status_code=status.HTTP_201_CREATED)
def add_my_reported_observation(
    patient_id: str,
    payload: PatientReportedObservationCreate,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    link = _require_verified_patient_link(db, user, patient_id)
    patient = db.get(PatientRow, link.patient_id)
    if patient is None or patient.archived_at is not None:
        raise HTTPException(status_code=404, detail="Patient record not found")
    row = ClinicalObservationRow(
        organization_id=link.organization_id, patient_id=patient_id,
        observation_type=payload.observation_type, value_numeric=payload.value_numeric,
        value_text=payload.value_text.strip() if payload.value_text else None,
        unit=payload.unit.strip() if payload.unit else None, observed_at=payload.observed_at,
        source="patient_reported", verification_status="unconfirmed", recorded_by=str(user.id),
        notes=payload.notes.strip() if payload.notes else None,
    )
    db.add(row)
    db.flush()
    _record_patient_report(db, link=link, user=user, patient_id=patient_id, record_type="clinical_observation", record_id=row.id)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "observation_type": row.observation_type, "verification_status": row.verification_status, "source": row.source, "recorded_at": row.recorded_at.isoformat()}


@router.post("/patients/{patient_id}/documents", status_code=status.HTTP_201_CREATED)
def upload_my_prescription_document(
    patient_id: str,
    request: Request,
    file: UploadFile = File(...),
    prescriber_name: str | None = Form(default=None),
    prescriber_specialty: str | None = Form(default=None),
    facility_name: str | None = Form(default=None),
    prescription_date: str | None = Form(default=None),
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
    x_request_id: str | None = Header(default=None),
) -> dict[str, Any]:
    link = _require_verified_patient_link(db, user, patient_id)
    pat = db.get(PatientRow, link.patient_id)
    if pat is None or pat.archived_at is not None:
        raise HTTPException(status_code=404, detail="Patient record not found")
    row, job = upload_linked_patient_document(
        db,
        organization_id=link.organization_id,
        patient_id=pat.id,
        actor_user_id=str(user.id),
        file=file,
        prescriber_name=prescriber_name,
        prescriber_specialty=prescriber_specialty,
        facility_name=facility_name,
        prescription_date=prescription_date,
        request_id=x_request_id,
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )
    return {
        "id": row.id,
        "patient_id": row.patient_id,
        "filename": row.original_filename,
        "content_type": row.content_type,
        "size_bytes": row.size_bytes,
        "prescriber_name": row.prescriber_name,
        "prescriber_specialty": row.prescriber_specialty,
        "facility_name": row.facility_name,
        "prescription_date": row.prescription_date,
        "job_id": job.id,
        "processing_status": job.status,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


@router.get("/patients/{patient_id}/prescription-jobs/{job_id}")
def get_my_prescription_job_detail(
    patient_id: str,
    job_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Patient-safe view of their own prescription processing and OCR results.

    OCR fields are deliberately returned as extracted/unverified data. This endpoint
    never exposes candidate catalogue payloads, reviewer identities, or internal errors.
    """
    link = _require_verified_patient_link(db, user, patient_id)
    job = db.scalar(select(PrescriptionProcessingJobRow).where(
        PrescriptionProcessingJobRow.id == job_id,
        PrescriptionProcessingJobRow.patient_id == patient_id,
        PrescriptionProcessingJobRow.organization_id == link.organization_id,
    ))
    if job is None:
        raise HTTPException(status_code=404, detail="Prescription processing job not found")
    pages = db.scalars(select(PrescriptionPageRow).where(
        PrescriptionPageRow.job_id == job_id, PrescriptionPageRow.patient_id == patient_id
    ).order_by(PrescriptionPageRow.page_number.asc())).all()
    extractions = db.scalars(select(PrescriptionExtractionRow).where(
        PrescriptionExtractionRow.job_id == job_id, PrescriptionExtractionRow.patient_id == patient_id
    ).order_by(PrescriptionExtractionRow.created_at.asc())).all()
    drafts = db.scalars(select(PrescriptionMedicationDraftRow).where(
        PrescriptionMedicationDraftRow.job_id == job_id, PrescriptionMedicationDraftRow.patient_id == patient_id
    ).order_by(PrescriptionMedicationDraftRow.page_number.asc(), PrescriptionMedicationDraftRow.line_index.asc())).all()
    verification = db.scalar(select(PrescriptionVerificationRow).where(
        PrescriptionVerificationRow.job_id == job_id, PrescriptionVerificationRow.patient_id == patient_id
    ).order_by(PrescriptionVerificationRow.verified_at.desc()))
    return {
        "job": {
            "id": job.id,
            "document_id": job.document_id,
            "status": job.status,
            "attempt_count": job.attempt_count,
            "created_at": job.created_at.isoformat() if job.created_at else None,
            "updated_at": job.updated_at.isoformat() if job.updated_at else None,
            "started_at": job.started_at.isoformat() if job.started_at else None,
            "completed_at": job.completed_at.isoformat() if job.completed_at else None,
            "error_code": job.error_code if job.status == "failed" else None,
            "error_message": job.error_message_sanitized if job.status == "failed" else None,
            "retryable": (
                job.status == "failed"
                and (job.error_code or "") not in {
                    "DOCUMENT_VALIDATION_ERROR",
                    "DOCUMENT_UNAVAILABLE",
                    "UNREADABLE_DOCUMENT",
                    "DOCUMENT_CORRUPTED",
                    "REUPLOAD_REQUIRED",
                }
            ),
        },
        "pages": [{"page_number": page.page_number, "confidence": page.page_ocr_confidence} for page in pages],
        "extractions": [{"version": item.extraction_version, "confidence": item.overall_ocr_confidence,
                         "created_at": item.created_at.isoformat() if item.created_at else None} for item in extractions],
        "medication_drafts": [{
            "id": draft.id, "page_number": draft.page_number,
            "medication_name": draft.medication_name, "strength": draft.strength,
            "dosage_form": draft.dosage_form, "route": draft.route, "dose": draft.dose,
            "frequency": draft.frequency, "duration": draft.duration, "instructions": draft.instructions,
            "ocr_confidence": draft.ocr_confidence, "extraction_confidence": draft.extraction_confidence,
            "review_status": draft.review_status,
            "confirmed_fields": ({"medication_name": draft.final_medication_name, "strength": draft.final_strength,
                "dosage_form": draft.final_dosage_form, "route": draft.final_route, "dose": draft.final_dose,
                "frequency": draft.final_frequency, "duration": draft.final_duration,
                "instructions": draft.final_instructions} if draft.review_status in {"confirmed", "edited"} else None),
        } for draft in drafts],
        "verification": ({"decision": verification.decision, "verified_at": verification.verified_at.isoformat(),
                          "patient_identity_confirmed": verification.patient_identity_confirmed}
                         if verification else None),
    }


@router.get("/patients/{patient_id}/documents/{document_id}/download")
def download_my_patient_document(
    patient_id: str,
    document_id: str,
    request: Request,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
    x_request_id: str | None = Header(default=None),
) -> dict[str, str | int]:
    """Return a short-lived signed download URL for the verified linked patient's document."""
    from ..storage.service import create_linked_patient_document_download_url

    link = _require_verified_patient_link(db, user, patient_id)
    return create_linked_patient_document_download_url(
        db,
        patient_id=patient_id,
        organization_id=str(link.organization_id),
        document_id=document_id,
        actor_user_id=str(user.id),
        request_id=x_request_id,
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )


@router.post("/patients/{patient_id}/prescription-jobs/{job_id}/retry")
def retry_my_prescription_job(
    patient_id: str,
    job_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Re-queue a recoverable failed prescription job while preserving prior review/extraction history."""
    from ..prescriptions.worker import NON_RETRYABLE_ERROR_CODES

    link = _require_verified_patient_link(db, user, patient_id)
    job = db.scalar(
        select(PrescriptionProcessingJobRow).where(
            PrescriptionProcessingJobRow.id == job_id,
            PrescriptionProcessingJobRow.patient_id == patient_id,
            PrescriptionProcessingJobRow.organization_id == str(link.organization_id),
        )
    )
    if job is None:
        raise HTTPException(status_code=404, detail="Prescription processing job not found")

    if job.status in {"queued", "processing"}:
        raise HTTPException(status_code=409, detail="Prescription job is already queued or processing")
    if job.status != "failed":
        raise HTTPException(status_code=409, detail="Only failed prescription jobs can be retried")
    if (job.error_code or "") in NON_RETRYABLE_ERROR_CODES:
        raise HTTPException(
            status_code=422,
            detail="This document could not be read automatically. Please upload a clearer copy instead of retrying.",
        )

    prev_error = job.error_code
    prev_attempts = job.attempt_count
    job.status = "queued"
    job.attempt_count = 0
    job.error_code = None
    job.error_message_sanitized = None
    job.started_at = None
    job.completed_at = None
    db.add(
        AuditEventRow(
            organization_id=str(link.organization_id),
            actor_user_id=str(user.id),
            action="patient_prescription_job_retry",
            target_type="prescription_job",
            target_id=job.id,
            details_json=json.dumps(
                {
                    "patient_id": patient_id,
                    "document_id": job.document_id,
                    "previous_error_code": prev_error,
                    "previous_attempt_count": prev_attempts,
                }
            ),
        )
    )
    db.commit()
    db.refresh(job)
    return {
        "job_id": job.id,
        "status": job.status,
        "attempt_count": job.attempt_count,
    }


@router.post("/patients/{patient_id}/corrections", status_code=status.HTTP_201_CREATED)
def submit_patient_correction_request(
    patient_id: str,
    payload: PatientCorrectionRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    link = _require_verified_patient_link(db, user, patient_id)
    ev = AuditEventRow(
        organization_id=link.organization_id,
        actor_user_id=str(user.id),
        action="patient_correction_request",
        target_type="patient",
        target_id=patient_id,
        details_json=json.dumps(
            {
                "medication_name": payload.medication_name,
                "message": payload.message,
                "requires_staff_review": True,
            }
        ),
    )
    db.add(ev)
    db.commit()
    return {"status": "submitted_for_review", "audit_event_id": ev.id}


@router.post("/patients/{patient_id}/link-user", status_code=status.HTTP_201_CREATED)
def link_user_to_patient(
    patient_id: str,
    payload: LinkPatientUserRequest,
    context: AuthorizationContext = Depends(require_permission("patient.update")),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    bind_rls_context(db, context, "patient.update")
    pat = db.scalar(
        select(PatientRow).where(
            PatientRow.id == patient_id,
            PatientRow.organization_id == str(context.organization_id),
            patient_access_exists(context, patient_id, "write"),
        )
    )
    if pat is None:
        raise HTTPException(status_code=404, detail="Patient not found or access denied")

    profile = db.scalar(
        select(ProfileRow).where(ProfileRow.email == payload.email.strip().lower(), ProfileRow.status == "active")
    )
    if profile is None:
        raise HTTPException(status_code=404, detail="No active user profile found for that email; user must sign in once.")

    existing = db.scalar(
        select(PatientUserLinkRow).where(
            PatientUserLinkRow.patient_id == patient_id,
            PatientUserLinkRow.user_id == profile.id,
        )
    )
    now = datetime.now(UTC)
    if existing is None:
        existing = PatientUserLinkRow(
            organization_id=str(context.organization_id),
            patient_id=patient_id,
            user_id=profile.id,
            verification_status="verified",
            verified_by=str(context.user_id),
            verified_at=now,
        )
        db.add(existing)
    else:
        existing.verification_status = "verified"
        existing.verified_by = str(context.user_id)
        existing.verified_at = now
        existing.revoked_at = None

    db.add(
        AuditEventRow(
            organization_id=str(context.organization_id),
            actor_user_id=str(context.user_id),
            action="patient_user_link",
            target_type="patient",
            target_id=patient_id,
            details_json=json.dumps({"linked_user_id": profile.id, "email": profile.email}),
        )
    )
    db.commit()
    return {"link_id": existing.id, "patient_id": patient_id, "user_id": profile.id, "status": "verified"}
