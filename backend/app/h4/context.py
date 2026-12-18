from __future__ import annotations

import re

from .reference import H4Reference

_NEGATION_RE = re.compile(
    r"\b(?:no\s+h/o|no\s+history\s+of|no\s+known|nkda|ruled\s+out|r/o|negative\s+for|denies|without|not\s+a\s+case\s+of)\b",
    re.IGNORECASE,
)

_CONDITION_SYNONYMS: dict[str, tuple[str, ...]] = {
    "hypertension": ("htn", "ht", "hypertension", "hypertensive", "high bp", "elevated bp", "raised bp", "bp"),
    "type2_diabetes": ("dm2", "t2dm", "dm", "diabetes", "diabetic", "sugar", "nidm", "niddm"),
    "dyslipidaemia": ("dyslipidaemia", "dyslipidemia", "hyperlipidemia", "hyperlipidaemia", "high cholesterol"),
    "ckd": ("ckd", "chronic kidney", "renal failure", "crf", "esrd", "kidney disease", "diabetic nephropathy"),
    "cad": ("cad", "coronary artery", "ihd", "ischemic heart", "ischaemic heart", "post mi", "mi", "angina", "acs", "cabg", "ptca", "pci"),
    "heart_failure": ("chf", "ccf", "hf", "hfref", "hfpef", "hfpeef", "heart failure", "heart falure", "cardiac failure", "caridac failure", "lvf", "cardiomyopathy", "dcmp"),
    "atrial_fibrillation": ("af", "afib", "a-fib", "atrial fibrillation"),
    "stroke": ("cva", "stroke", "tia", "cerebrovascular"),
    "dvt_pe": ("dvt", "pe", "pulmonary embolism", "deep vein thrombosis", "vte"),
    "mechanical_valve": ("mvr", "avr", "mechanical valve", "prosthetic valve", "valve replacement"),
    "asthma": ("asthma", "ba", "bronchial asthma", "reactive airway disease"),
    "copd": ("copd", "chronic bronchitis", "emphysema", "coad"),
    "peptic_ulcer": ("pud", "peptic ulcer", "gastric ulcer", "duodenal ulcer", "ugi bleed", "gi bleed", "melena"),
    "gerd": ("gerd", "apd", "acid peptic", "reflux", "gastritis"),
    "chronic_liver_disease": ("cld", "cirrhosis", "cirrhotic", "chronic hepatitis", "liver disease", "hepatic", "nafld", "mash", "alcohol liver"),
    "hypothyroidism": ("hypothyroid", "hypothyroidism", "myxedema"),
    "hyperthyroidism": ("hyperthyroid", "hyperthyroidism", "graves", "thyrotoxicosis"),
    "osteoarthritis": ("oa", "osteoarthritis", "oa knee"),
    "low_back_pain": ("lbp", "low back pain", "spondylosis", "sciatica", "ivdp"),
    "rheumatoid_arthritis": ("ra", "rheumatoid arthritis"),
    "gout": ("gout", "hyperuricemia", "hyperuricaemia"),
    "osteoporosis": ("osteoporosis", "osteopenia"),
    "epilepsy": ("epilepsy", "seizure", "seizures", "gtcs", "convulsion"),
    "depression": ("depression", "mdd", "depressive"),
    "anxiety": ("anxiety", "gad", "panic disorder"),
    "bipolar": ("bipolar", "bpad", "mania"),
    "schizophrenia": ("schizophrenia", "psychosis"),
    "insomnia": ("insomnia", "sleep disorder"),
    "parkinsons": ("parkinson", "parkinsons", "parkinson's", "pd"),
    "dementia": ("dementia", "demntia", "alzheimer", "alzheimers"),
    "neuropathy": ("neuropathy", "dpn", "peripheral neuropathy"),
    "migraine": ("migraine",),
    "vertigo": ("vertigo", "bppv", "meniere"),
    "bph": ("bph", "prostatic hyperplasia", "prostatomegaly"),
    "overactive_bladder": ("oab", "overactive bladder"),
    "erectile_dysfunction": ("erectile dysfunction", "ed"),
    "uti": ("uti", "urinary tract infection"),
    "respiratory_infection": ("lrti", "urti", "pneumonia", "respiratory infection"),
    "tuberculosis": ("tb", "ptb", "tuberculosis", "att"),
    "anaemia": ("anaemia", "anemia", "ida", "hb low"),
    "allergic_rhinitis": ("allergic rhinitis", "urticaria"),
    "angle_closure_glaucoma": ("glaucoma", "angle closure", "angle-closure"),
    "g6pd_deficiency": ("g6pd",),
    "myasthenia_gravis": ("myasthenia", "myasthenia gravis"),
    "acne": ("acne",),
    "pregnancy_related": ("gdm", "pih", "eclampsia", "preeclampsia"),
    "infertility_or_gyn": ("pcos", "aub", "dub", "infertility"),
    "hepatitis_b": ("hbv", "hepatitis b", "chb"),
    "skin_fungal": ("tinea", "fungal", "onychomycosis"),
    "ibs_gi_spasm": ("ibs", "irritable bowel", "colic"),
    "nausea_vomiting": ("nausea", "vomiting"),
    "cough_cold": ("cough", "cold", "coryza"),
    "fever": ("fever", "pyrexia"),
    "headache": ("headache",),
}

_ALLERGY_SYNONYMS: dict[str, tuple[str, ...]] = {
    "penicillin_allergy": ("penicillin", "pcn", "amoxicillin", "ampicillin", "augmentin", "beta-lactam", "beta lactam"),
    "sulfonamide_allergy": ("sulfa", "sulfonamide", "sulphonamide", "cotrimoxazole", "bactrim", "septran"),
    "nsaid_hypersensitivity": ("nsaid", "nsaids", "aspirin", "asa", "ibuprofen", "diclofenac", "naproxen", "painkiller"),
}


def _match_terms(segment_lower: str, terms: tuple[str, ...]) -> bool:
    for term in terms:
        if len(term) <= 3:
            if re.search(rf"\b{re.escape(term)}\b", segment_lower):
                return True
        else:
            if term in segment_lower:
                return True
    return False


def extract_active_conditions(
    diagnoses_text: str,
    allergies_text: str,
    pregnant_flag: str,
    ref: H4Reference,
) -> set[str]:
    """Extract active official condition_ids from diagnoses, allergies, and pregnancy flag."""
    active: set[str] = set()

    if str(pregnant_flag).strip().upper() == "Y":
        active.add("pregnancy")

    # Parse diagnoses with per-clause negation handling
    for raw_seg in re.split(r"[;\n,]", str(diagnoses_text or "")):
        seg = raw_seg.strip().lower()
        if not seg or _NEGATION_RE.search(seg):
            continue
        for cid, terms in _CONDITION_SYNONYMS.items():
            if _match_terms(seg, terms):
                active.add(cid)
        if re.search(r"\b(?:lvef|ef)\s*(?:<|<=)?\s*(?:[1-3][0-9]|4[0-4])\s*%", seg):
            active.add("heart_failure")
        for cid, cdef in ref.conditions.items():
            if cdef.kind == "diagnosis" and cdef.example_terms and _match_terms(seg, cdef.example_terms):
                active.add(cid)

    # Parse allergies with NKDA / negation handling
    for raw_seg in re.split(r"[;\n,]", str(allergies_text or "")):
        seg = raw_seg.strip().lower()
        if not seg or _NEGATION_RE.search(seg):
            continue
        for cid, terms in _ALLERGY_SYNONYMS.items():
            if _match_terms(seg, terms):
                active.add(cid)
        if _match_terms(seg, _CONDITION_SYNONYMS["asthma"]):
            active.add("asthma")

    return active
