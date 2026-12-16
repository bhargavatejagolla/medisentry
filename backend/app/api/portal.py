from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any, Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Request, UploadFile, status
from pydantic import BaseModel, ConfigDict, Field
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
    AuditEventRow,
    OperationalNotificationRow,
    OrganizationAccessRequestRow,
    OrganizationMembershipRow,
    OrganizationRow,
    PatientDocumentRow,
    PatientMedicationRow,
    PatientRow,
    PatientUserLinkRow,
    PermissionRow,
    PrescriptionProcessingJobRow,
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

    return {
        "patient": {
            "id": pat.id,
            "display_name": pat.display_name,
            "age": pat.age,
            "egfr": pat.egfr,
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
            }
            for m in meds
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
