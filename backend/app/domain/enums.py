from enum import Enum


class Severity(str, Enum):
    """Severity is ONLY ever populated from reference data. Never invented."""

    HIGH = "high"
    MODERATE = "moderate"
    LOW = "low"
    REVIEW_RECOMMENDED = "review_recommended"  # flag exists but no rule -> ask clinician
    INFO = "info"


class IssueType(str, Enum):
    INTERACTION = "interaction"
    DUPLICATE = "duplicate"
    RENAL = "renal"
    CONTRAINDICATION = "contraindication"
    POLYPHARMACY = "polypharmacy"


class MedStatus(str, Enum):
    ACTIVE = "active"
    DISCONTINUED = "discontinued"
    ON_HOLD = "on_hold"
    HISTORICAL = "historical"
    UNKNOWN = "unknown"


class MedSource(str, Enum):
    PATIENT = "patient"
    CLINICIAN = "clinician"
    UPLOAD = "upload"
    IMPORT = "import"
