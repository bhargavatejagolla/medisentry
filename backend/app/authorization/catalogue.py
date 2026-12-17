"""Canonical authorization catalogue and descriptive metadata; runtime grants come from PostgreSQL."""

from __future__ import annotations

from dataclasses import dataclass

PERMISSIONS: dict[str, str] = {
    "patient.read": "View patient records within an authorized organization.",
    "patient.create": "Create patient records within an authorized organization.",
    "patient.update": "Update patient records within an authorized organization.",
    "assessment.preview": "Run a non-persisted medication safety preview.",
    "assessment.run": "Create and persist a medication safety assessment.",
    "assessment.read": "Read persisted assessments and their history.",
    "alert.read": "Read medication safety alerts.",
    "alert.review": "Acknowledge, escalate or dismiss alerts with a reason.",
    "dashboard.read": "View organization dashboard and work queues.",
    "membership.read": "View the assignable role catalogue and membership access metadata.",
    "membership.role.assign": "Assign or revoke non-administrator staff roles.",
    "membership.manage": "Invite, suspend or revoke organization memberships.",
    "audit.read": "Read organization audit history.",
    "organization.manage": "Manage organization settings.",
    "governance.manage": "Review, approve, and retire clinical evidence, catalogue versions, and intelligence governance artifacts.",
    "platform.manage": "Perform platform-wide privileged administration.",
    "document.read": "Read documents attached to individually authorized patients.",
    "document.upload": "Upload validated documents to individually authorized patients.",
    "prescription.review": "Review OCR-extracted prescription drafts, fields, candidates, and reconciliation findings.",
    "prescription.verify": "Submit final pharmacist or clinician verification or re-upload decisions for prescriptions.",
    "prescription.reconcile": "Run and inspect prescription medication reconciliation analyses.",
    "medication.identity.resolve": "Review and confirm canonical medication identities for patient medications and reconciliation items.",
}

ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    "organization_administrator": frozenset({
        "organization.manage",
        "membership.read",
        "membership.role.assign",
        "membership.manage",
        "audit.read",
        "dashboard.read",
    }),
    "clinician": frozenset({
        "patient.read", "patient.create", "patient.update",
        "assessment.preview", "assessment.run", "assessment.read",
        "alert.read", "alert.review", "dashboard.read", "document.read", "document.upload",
        "prescription.review", "prescription.verify", "prescription.reconcile",
        "medication.identity.resolve",
    }),
    "pharmacist": frozenset({
        "patient.read",
        "assessment.preview", "assessment.read",
        "alert.read", "alert.review", "dashboard.read", "audit.read",
        "document.read", "prescription.review", "prescription.verify", "prescription.reconcile",
        "medication.identity.resolve",
    }),
    "reviewer": frozenset({
        "patient.read", "assessment.read", "alert.read", "alert.review",
        "dashboard.read", "audit.read", "document.read",
        "prescription.review", "prescription.reconcile",
    }),
    "intake_staff": frozenset({
        "patient.read", "patient.create", "dashboard.read", "document.read", "document.upload",
    }),
    "governance_reviewer": frozenset({
        "patient.read", "assessment.read", "alert.read", "dashboard.read", "audit.read", "governance.manage",
    }),
    "auditor": frozenset({
        "patient.read", "assessment.read", "alert.read", "dashboard.read", "audit.read",
    }),
    # Reserved for a separately controlled operator provisioning workflow.
    "platform_administrator": frozenset(PERMISSIONS),
}


@dataclass(frozen=True)
class PermissionMetadata:
    key: str
    description: str
    category: str
    risk_level: str  # "critical" | "high" | "medium" | "low"
    protected: bool
    intended_action: str
    api_areas: tuple[str, ...]


@dataclass(frozen=True)
class RoleMetadata:
    key: str
    display_name: str
    description: str
    category: str
    audience: str  # "staff" | "patient" | "platform"
    assignable: bool
    reserved: bool


PERMISSION_METADATA: dict[str, PermissionMetadata] = {
    "patient.read": PermissionMetadata(
        key="patient.read",
        description=PERMISSIONS["patient.read"],
        category="Patient access",
        risk_level="medium",
        protected=True,
        intended_action="read",
        api_areas=("patients", "clinical", "pharmacy", "reconciliation", "monitoring"),
    ),
    "patient.create": PermissionMetadata(
        key="patient.create",
        description=PERMISSIONS["patient.create"],
        category="Patient access",
        risk_level="high",
        protected=True,
        intended_action="write",
        api_areas=("patients",),
    ),
    "patient.update": PermissionMetadata(
        key="patient.update",
        description=PERMISSIONS["patient.update"],
        category="Patient access",
        risk_level="high",
        protected=True,
        intended_action="write",
        api_areas=("patients", "clinical", "medications", "monitoring", "prescriptions"),
    ),
    "patient.own.read": PermissionMetadata(
        key="patient.own.read",
        description="View own verified patient medication and safety records.",
        category="Patient access",
        risk_level="medium",
        protected=True,
        intended_action="read",
        api_areas=("portal", "auth"),
    ),
    "patient.own.document.upload": PermissionMetadata(
        key="patient.own.document.upload",
        description="Upload own prescription documents for review.",
        category="Document management",
        risk_level="low",
        protected=False,
        intended_action="write",
        api_areas=("portal",),
    ),
    "patient.own.correction.request": PermissionMetadata(
        key="patient.own.correction.request",
        description="Submit medication correction or clarification requests.",
        category="Patient access",
        risk_level="low",
        protected=False,
        intended_action="write",
        api_areas=("portal",),
    ),
    "assessment.preview": PermissionMetadata(
        key="assessment.preview",
        description=PERMISSIONS["assessment.preview"],
        category="Clinical assessment",
        risk_level="low",
        protected=False,
        intended_action="execute",
        api_areas=("assessments",),
    ),
    "assessment.run": PermissionMetadata(
        key="assessment.run",
        description=PERMISSIONS["assessment.run"],
        category="Clinical assessment",
        risk_level="critical",
        protected=True,
        intended_action="execute",
        api_areas=("assessments", "alerts"),
    ),
    "assessment.read": PermissionMetadata(
        key="assessment.read",
        description=PERMISSIONS["assessment.read"],
        category="Clinical assessment",
        risk_level="medium",
        protected=True,
        intended_action="read",
        api_areas=("assessments",),
    ),
    "alert.read": PermissionMetadata(
        key="alert.read",
        description=PERMISSIONS["alert.read"],
        category="Alerts and escalation",
        risk_level="medium",
        protected=True,
        intended_action="read",
        api_areas=("alerts", "workqueue", "pharmacy", "organization"),
    ),
    "alert.review": PermissionMetadata(
        key="alert.review",
        description=PERMISSIONS["alert.review"],
        category="Alerts and escalation",
        risk_level="high",
        protected=True,
        intended_action="approve",
        api_areas=("alerts", "pharmacy"),
    ),
    "dashboard.read": PermissionMetadata(
        key="dashboard.read",
        description=PERMISSIONS["dashboard.read"],
        category="Membership and administration",
        risk_level="low",
        protected=False,
        intended_action="read",
        api_areas=("dashboard",),
    ),
    "document.read": PermissionMetadata(
        key="document.read",
        description=PERMISSIONS["document.read"],
        category="Document management",
        risk_level="medium",
        protected=True,
        intended_action="read",
        api_areas=("documents", "prescriptions"),
    ),
    "document.upload": PermissionMetadata(
        key="document.upload",
        description=PERMISSIONS["document.upload"],
        category="Document management",
        risk_level="medium",
        protected=True,
        intended_action="write",
        api_areas=("documents", "prescriptions"),
    ),
    "prescription.review": PermissionMetadata(
        key="prescription.review",
        description=PERMISSIONS["prescription.review"],
        category="Prescription workflow",
        risk_level="medium",
        protected=True,
        intended_action="write",
        api_areas=("prescriptions", "pharmacy", "catalogue", "medication_intelligence"),
    ),
    "prescription.verify": PermissionMetadata(
        key="prescription.verify",
        description=PERMISSIONS["prescription.verify"],
        category="Prescription workflow",
        risk_level="critical",
        protected=True,
        intended_action="approve",
        api_areas=("prescriptions", "pharmacy", "reconciliation"),
    ),
    "prescription.reconcile": PermissionMetadata(
        key="prescription.reconcile",
        description=PERMISSIONS["prescription.reconcile"],
        category="Prescription workflow",
        risk_level="high",
        protected=True,
        intended_action="execute",
        api_areas=("prescriptions", "reconciliation", "pharmacy"),
    ),
    "medication.identity.resolve": PermissionMetadata(
        key="medication.identity.resolve",
        description=PERMISSIONS["medication.identity.resolve"],
        category="Medication management",
        risk_level="critical",
        protected=True,
        intended_action="approve",
        api_areas=("catalogue", "reconciliation", "medication_intelligence", "pharmacy"),
    ),
    "membership.read": PermissionMetadata(
        key="membership.read",
        description=PERMISSIONS["membership.read"],
        category="Membership and administration",
        risk_level="medium",
        protected=True,
        intended_action="read",
        api_areas=("roles", "organization"),
    ),
    "membership.role.assign": PermissionMetadata(
        key="membership.role.assign",
        description=PERMISSIONS["membership.role.assign"],
        category="Membership and administration",
        risk_level="critical",
        protected=True,
        intended_action="write",
        api_areas=("roles", "alerts"),
    ),
    "membership.manage": PermissionMetadata(
        key="membership.manage",
        description=PERMISSIONS["membership.manage"],
        category="Membership and administration",
        risk_level="critical",
        protected=True,
        intended_action="write",
        api_areas=("roles", "rls"),
    ),
    "audit.read": PermissionMetadata(
        key="audit.read",
        description=PERMISSIONS["audit.read"],
        category="Audit and governance",
        risk_level="medium",
        protected=True,
        intended_action="read",
        api_areas=("audit", "organization", "observability", "medication_intelligence"),
    ),
    "organization.manage": PermissionMetadata(
        key="organization.manage",
        description=PERMISSIONS["organization.manage"],
        category="Audit and governance",
        risk_level="critical",
        protected=True,
        intended_action="admin",
        api_areas=("organization", "alerts"),
    ),
    "governance.manage": PermissionMetadata(
        key="governance.manage",
        description=PERMISSIONS["governance.manage"],
        category="Audit and governance",
        risk_level="critical",
        protected=True,
        intended_action="approve",
        api_areas=("clinical_intelligence", "medication_intelligence", "catalogue"),
    ),
    "platform.manage": PermissionMetadata(
        key="platform.manage",
        description=PERMISSIONS["platform.manage"],
        category="Platform administration",
        risk_level="critical",
        protected=True,
        intended_action="admin",
        api_areas=("platform", "alerts"),
    ),
}


ROLE_CATALOGUE_META: dict[str, RoleMetadata] = {
    "clinician": RoleMetadata(
        key="clinician",
        display_name="Clinician",
        description="Create and assess patient records and review clinical information.",
        category="Clinical",
        audience="staff",
        assignable=True,
        reserved=False,
    ),
    "pharmacist": RoleMetadata(
        key="pharmacist",
        display_name="Pharmacist",
        description="Verify medication identities, reconcile multi-doctor lists, resolve ambiguities, and review safety alerts.",
        category="Pharmacy",
        audience="staff",
        assignable=True,
        reserved=False,
    ),
    "reviewer": RoleMetadata(
        key="reviewer",
        display_name="Reviewer",
        description="Review safety alerts and audit history without changing patient medication data.",
        category="Review",
        audience="staff",
        assignable=True,
        reserved=False,
    ),
    "intake_staff": RoleMetadata(
        key="intake_staff",
        display_name="Intake Staff",
        description="Register patients, upload multi-doctor prescriptions, and manage document intake.",
        category="Intake",
        audience="staff",
        assignable=True,
        reserved=False,
    ),
    "governance_reviewer": RoleMetadata(
        key="governance_reviewer",
        display_name="Governance Reviewer",
        description="Review clinical evidence sources, rule approvals, feedback datasets, and signed ML models.",
        category="Governance",
        audience="staff",
        assignable=True,
        reserved=False,
    ),
    "auditor": RoleMetadata(
        key="auditor",
        display_name="Auditor",
        description="Read-only inspection of authorized audit trails, assessments, and provenance.",
        category="Audit",
        audience="staff",
        assignable=True,
        reserved=False,
    ),
    "organization_administrator": RoleMetadata(
        key="organization_administrator",
        display_name="Organization Administrator",
        description="Manage organization operations and staff, excluding platform administration.",
        category="Administration",
        audience="staff",
        assignable=False,
        reserved=True,
    ),
    "platform_administrator": RoleMetadata(
        key="platform_administrator",
        display_name="Platform Administrator",
        description="Reserved for explicitly provisioned platform operators.",
        category="Platform",
        audience="platform",
        assignable=False,
        reserved=True,
    ),
    "patient": RoleMetadata(
        key="patient",
        display_name="Patient",
        description="Linked patient with access strictly to own records.",
        category="Patient",
        audience="patient",
        assignable=False,
        reserved=True,
    ),
}
