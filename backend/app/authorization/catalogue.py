"""Canonical authorization catalogue; migrations seed the same stable keys."""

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
    "platform.manage": "Perform platform-wide privileged administration.",
    "document.read": "Read documents attached to individually authorized patients.",
    "document.upload": "Upload validated documents to individually authorized patients.",
    "prescription.review": "Review OCR-extracted prescription drafts, fields, candidates, and reconciliation findings.",
    "prescription.verify": "Submit final pharmacist or clinician verification or re-upload decisions for prescriptions.",
    "prescription.reconcile": "Run and inspect prescription medication reconciliation analyses.",
    "medication.identity.resolve": "Review and confirm canonical medication identities for patient medications and reconciliation items.",
}

ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    "organization_administrator": frozenset(PERMISSIONS) - {"platform.manage"},
    "clinician": frozenset({
        "patient.read", "patient.create", "patient.update",
        "assessment.preview", "assessment.run", "assessment.read",
        "alert.read", "dashboard.read", "document.read", "document.upload",
        "prescription.review", "prescription.verify", "prescription.reconcile",
        "medication.identity.resolve",
    }),
    "pharmacist": frozenset({
        "patient.read", "patient.update",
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
    # Reserved for a separately controlled operator provisioning workflow.
    "platform_administrator": frozenset(PERMISSIONS),
}
