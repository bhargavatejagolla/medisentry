from __future__ import annotations

from dataclasses import dataclass
import re

import jellyfish
from rapidfuzz import fuzz, process

from .ml_resolver import load_h4_ml_resolver
from .reference import H4Reference, norm_key

_FORM_WORDS = {
    "tab", "tab.", "t.", "t", "cap", "cap.", "c.", "inj", "inj.", "syp", "syp.",
    "syr", "syr.", "inh", "inh.", "mdi", "rotacap", "sachet", "sach.", "sach",
    "patch", "susp", "susp.", "drops", "drop", "powder", "neb", "respule",
    "gel", "oint", "ointment", "cream", "lotion", "syrup", "tablet", "tablets",
    "capsule", "capsules", "injection", "solution", "spray", "nasal", "eye",
}

_STOP_WORDS = {
    "od", "bd", "tds", "qid", "hs", "sos", "prn", "bid", "tid", "bbf", "abf",
    "once", "twice", "thrice", "x", "at", "if", "after", "before", "weekly",
    "every", "daily", "puffs", "puff", "empty", "stomach", "ml", "u", "iu",
    "mg", "mcg", "g", "gm", "-", "--", "(cont.)", "(opd)", "continue", "cont",
    "bedtime", "morning", "night", "food", "bf", "meals", "meal", "days", "day",
    "wk", "wks", "weeks", "month", "months", "pain", "sos.",
}

_STOPPED_RE = re.compile(
    r"\b(?:stopped|discontinued|discont\.?|stop\b|d/c|withheld|withdrawn|hold\b|omit(?:ted)?\b)",
    re.IGNORECASE,
)

_NON_DRUG_HINTS = (
    "physiotherapy", "physio", "bp charting", "charting", "glucometer", "strips",
    "salt restriction", "fluid restriction", "diet", "exercise", "walking",
    "lifestyle", "counseling", "counselling", "review", "follow up", "follow-up",
    "cbc", "rft", "lft", "hba1c", "ecg", "echo", "x-ray", "xray", "ultrasound",
    "usg", "monitor", "weight check", "sugar charting", "nebulization",
    "steam inhalation", "warm saline", "dressing",
    "pen needle", "needles", "syringe", "lancet",
)

# Authoritative clinical abbreviations / Indian synonyms mapped ONLY to official H4 generics
_CLINICAL_SYNONYMS: dict[str, tuple[str, ...]] = {
    "pcm": ("paracetamol",),
    "acetaminophen": ("paracetamol",),
    "crocin": ("paracetamol",),
    "dolo": ("paracetamol",),
    "ismn": ("isosorbide mononitrate",),
    "isdn": ("isosorbide dinitrate",),
    "vitd3": ("cholecalciferol",),
    "vitamind3": ("cholecalciferol",),
    "d3": ("cholecalciferol",),
    "frusemide": ("furosemide",),
    "lthyroxine": ("levothyroxine",),
    "thyroxine": ("levothyroxine",),
    "sodabicarb": ("sodium bicarbonate",),
    "sodiumbicarb": ("sodium bicarbonate",),
    "amoxyclav": ("amoxicillin", "clavulanic acid"),
    "coamoxiclav": ("amoxicillin", "clavulanic acid"),
    "amoxicillinclavulanate": ("amoxicillin", "clavulanic acid"),
    "cotrimoxazole": ("sulfamethoxazole", "trimethoprim"),
    "calcium": ("calcium carbonate",),
    "calciumvitd3": ("calcium carbonate", "cholecalciferol"),
    "calciumd3": ("calcium carbonate", "cholecalciferol"),
    "insulin3070": ("insulin isophane", "insulin regular"),
    "huminsulin3070": ("insulin isophane", "insulin regular"),
    "mixtard3070": ("insulin isophane", "insulin regular"),
    "vitb12": ("methylcobalamin",),
    "mecobalamin": ("methylcobalamin",),
    "pantop": ("pantoprazole",),
    "atorva": ("atorvastatin",),
    "rosuva": ("rosuvastatin",),
    "met": ("metformin",),
    "glimep": ("glimepiride",),
    "ecosprin": ("aspirin",),
    "asa": ("aspirin",),
    "hctz": ("hydrochlorothiazide",),
    "tzp": ("piperacillin", "tazobactam"),
    "piptaz": ("piperacillin", "tazobactam"),
    "pipzo": ("piperacillin", "tazobactam"),
    "levo": ("levocetirizine",),
    "lc": ("levocetirizine",),
    "montair": ("montelukast",),
    "montelukastlc": ("levocetirizine", "montelukast"),
    "monteleukastlc": ("levocetirizine", "montelukast"),
}


def _skeleton(text: str) -> str:
    """Consonant skeleton for catching vowel-dropped abbreviations (e.g. Pntp -> pntp)."""
    s = norm_key(text)
    if not s:
        return ""
    return s[0] + re.sub(r"[aeiou]", "", s[1:])


@dataclass(frozen=True, slots=True)
class ResolvedEntry:
    written_token: str
    generics: tuple[str, ...]
    confidence: float
    method: str
    is_stopped: bool = False


class H4MedicationResolver:
    """High-accuracy medication entry resolver for the official H4 reference tables."""

    def __init__(self, ref: H4Reference) -> None:
        self.ref = ref
        self.exact_lookup: dict[str, tuple[str, ...]] = {}
        self.combo_lookup: dict[str, tuple[str, ...]] = {}
        self.skeleton_lookup: dict[str, list[tuple[str, ...]]] = {}
        self.all_keys: list[str] = []

        for g, info in ref.drugs.items():
            gk = norm_key(g)
            self._register(gk, (g,))
            for b in info.common_brands:
                self._register(norm_key(b), (g,))

        for combo in ref.combos:
            bk = norm_key(combo.brand_name)
            sk = norm_key(f"{combo.brand_name} {combo.strength_label}") if combo.strength_label else bk
            self.combo_lookup.setdefault(sk, combo.generic_components)
            self.combo_lookup.setdefault(bk, combo.generic_components)
            self._register(sk, combo.generic_components)
            self._register(bk, combo.generic_components)

        for syn_k, gens in _CLINICAL_SYNONYMS.items():
            if all(g in ref.drugs for g in gens):
                self._register(syn_k, gens)

        self.all_keys = list(self.exact_lookup.keys())

    def _register(self, k: str, gens: tuple[str, ...]) -> None:
        if not k:
            return
        self.exact_lookup.setdefault(k, tuple(sorted(gens)))
        sk = _skeleton(k)
        if sk:
            bucket = self.skeleton_lookup.setdefault(sk, [])
            if tuple(sorted(gens)) not in bucket:
                bucket.append(tuple(sorted(gens)))

    @staticmethod
    def split_entries(med_list: str) -> list[str]:
        return [t.strip() for t in re.split(r"[;\n]", str(med_list or "")) if t.strip()]

    @staticmethod
    def _is_non_drug(entry: str) -> bool:
        low = entry.strip().lower()
        return any(hint in low for hint in _NON_DRUG_HINTS)

    @staticmethod
    def _clean_candidate_tokens(entry: str) -> list[str]:
        # Normalize spaces around hyphens like "Ecosprin - AV" -> "Ecosprin-AV"
        cleaned = re.sub(r"\s*-\s*", "-", entry.strip())
        # Remove parentheticals like "(cont.)" or "(OPD)"
        cleaned = re.sub(r"\([^)]*\)", " ", cleaned)
        words = cleaned.split()
        while words and words[0].lower().rstrip(".") in {w.rstrip(".") for w in _FORM_WORDS}:
            words = words[1:]

        name_words: list[str] = []
        for w in words:
            lw = w.lower().strip(",;")
            if lw in _STOP_WORDS:
                break
            if re.match(r"^[0-9]+(?:mg|mcg|g|gm|ml|iu|%|/[0-9]+)?$", lw):
                break
            if re.fullmatch(r"[0-9]-[0-9]-[0-9].*", lw):
                break
            name_words.append(w)
        return name_words

    def resolve_entry(self, entry: str) -> ResolvedEntry:
        is_stopped = bool(_STOPPED_RE.search(entry))
        if self._is_non_drug(entry):
            return ResolvedEntry(entry, (), 1.0, "non_drug", is_stopped=is_stopped)

        # Strip leading/trailing stopped/discontinued markers before resolving the drug name
        clean_entry = re.sub(r"^\s*(?:x|stop(?:ped)?|d/c|hold|omit(?:ted)?)\s+", "", entry, flags=re.IGNORECASE)
        if is_stopped:
            clean_entry = _STOPPED_RE.split(clean_entry, maxsplit=1)[0].strip(" -,(;[")
        if not clean_entry:
            clean_entry = entry

        # Handle explicit '+', '/', or '-' combination generics like "budesonide/formoterol", "carbidopa-levodopa"
        for sep in ("+", "/"):
            if sep in clean_entry:
                parts = [p.strip() for p in clean_entry.split(sep) if p.strip()]
                if len(parts) >= 2:
                    combined: list[str] = []
                    all_ok = True
                    for p in parts:
                        sub = self._resolve_core(p)
                        if sub.generics and sub.confidence >= 0.85:
                            combined.extend(sub.generics)
                        else:
                            all_ok = False
                    if combined and all_ok:
                        return ResolvedEntry(
                            entry, tuple(sorted(set(combined))), 0.94, "generic_combo", is_stopped=is_stopped
                        )

        res = self._resolve_core(clean_entry)
        if res.method in ("unresolved", "fuzzy") and "-" in clean_entry:
            # Try splitting hyphenated combos like "carbidopa-levodopa" or "monteleukast-LC"
            hy_parts = [p.strip() for p in re.sub(r"\s*-\s*", "-", clean_entry).split("-") if p.strip()]
            if len(hy_parts) >= 2 and not all(p.isdigit() for p in hy_parts):
                combined_hy: list[str] = []
                for p in hy_parts:
                    sub = self._resolve_core(p)
                    if sub.generics and sub.confidence >= 0.80:
                        combined_hy.extend(sub.generics)
                if len(set(combined_hy)) >= 2:
                    res = ResolvedEntry(entry, tuple(sorted(set(combined_hy))), 0.91, "generic_combo")

        # ML Hybrid Gate & Fallback:
        # 1) Prevent unresolved non-drug notes (e.g. "Plenty of oral fluids") from false matches
        # 2) Resolve misspellings/OCR typos when deterministic is unresolved, or when ML strictly
        #    outperforms a lower-confidence fuzzy match (never overwrite unambiguous skeleton matches).
        if res.method in ("unresolved", "fuzzy"):
            ml_resolver = load_h4_ml_resolver()
            if ml_resolver is not None:
                ml_pred = ml_resolver.predict(entry)
                if ml_pred.is_non_drug:
                    return ResolvedEntry(entry, (), ml_pred.confidence, "ml_non_drug", is_stopped=is_stopped)
                if ml_pred.generics and (
                    res.method == "unresolved"
                    or (ml_pred.confidence >= 0.88 and ml_pred.confidence > res.confidence + 0.05)
                ):
                    res = ResolvedEntry(entry, ml_pred.generics, max(res.confidence, round(ml_pred.confidence, 2)), "ml_hybrid")

        if is_stopped:
            return ResolvedEntry(entry, res.generics, res.confidence, res.method, is_stopped=True)
        return res

    def _resolve_core(self, entry: str) -> ResolvedEntry:
        # First try keeping strength/ratio suffixes (e.g., "Huminsulin 30/70", "Glycomet-GP1")
        raw_no_prefix = re.sub(r"\s*-\s*", "-", re.sub(r"\([^)]*\)", " ", entry.strip())).split()
        while raw_no_prefix and raw_no_prefix[0].lower().rstrip(".") in {w.rstrip(".") for w in _FORM_WORDS}:
            raw_no_prefix = raw_no_prefix[1:]
        for n in range(min(4, len(raw_no_prefix)), 0, -1):
            rk = norm_key(" ".join(raw_no_prefix[:n]))
            if rk in self.combo_lookup:
                return ResolvedEntry(entry, self.combo_lookup[rk], 0.99, "exact_combo")
            if rk in self.exact_lookup:
                return ResolvedEntry(entry, self.exact_lookup[rk], 0.99, "exact")

        words = self._clean_candidate_tokens(entry)
        if not words:
            return ResolvedEntry(entry, (), 0.0, "unresolved")

        # 1. Exact longest-prefix match (handles multi-word brands & strength suffixes)
        for n in range(len(words), 0, -1):
            k = norm_key(" ".join(words[:n]))
            if k in self.combo_lookup:
                return ResolvedEntry(entry, self.combo_lookup[k], 0.99, "exact_combo")
            if k in self.exact_lookup:
                return ResolvedEntry(entry, self.exact_lookup[k], 0.99, "exact")

        # 2. Trailing-dot prefix truncation (e.g. "Sodami.", "Dyna.")
        joined = " ".join(words)
        is_truncated = joined.endswith(".") or any(w.endswith(".") for w in words)
        full_k = norm_key(joined)
        if is_truncated and len(full_k) >= 4:
            prefix_hits = [
                self.exact_lookup[k]
                for k in self.all_keys
                if k.startswith(full_k)
            ]
            unique_hits = list(dict.fromkeys(prefix_hits))
            if len(unique_hits) == 1:
                return ResolvedEntry(entry, unique_hits[0], 0.90, "prefix_truncated")

        # 3. Consonant skeleton fallback (only if unambiguous and >= 4 chars)
        if len(full_k) >= 4:
            sk = _skeleton(full_k)
            sk_hits = self.skeleton_lookup.get(sk, [])
            if len(sk_hits) == 1:
                return ResolvedEntry(entry, sk_hits[0], 0.86, "skeleton")

        # 4. Fuzzy + phonetic matching (full-string ratio prevents partial-substring traps)
        candidates_to_try = [full_k]
        if len(words) > 1:
            candidates_to_try.append(norm_key(" ".join(words[:2])))
            candidates_to_try.append(norm_key(words[0]))

        best_gens: tuple[str, ...] = ()
        best_score = 0.0
        for qk in candidates_to_try:
            if len(qk) < 4:
                continue
            q_meta = jellyfish.metaphone(qk)
            matches = process.extract(qk, self.all_keys, scorer=fuzz.ratio, limit=5)
            for mk, score, _ in matches:
                if abs(len(mk) - len(qk)) > max(4, len(mk) // 2):
                    continue
                m_meta = jellyfish.metaphone(mk)
                bonus = 10.0 if q_meta and q_meta == m_meta else 0.0
                if mk.startswith(qk[:3]):
                    bonus += 4.0
                adj_score = min(100.0, score + bonus)
                if adj_score > best_score and adj_score >= 74:
                    best_score = adj_score
                    best_gens = self.exact_lookup[mk]

        if best_gens and best_score >= 74:
            return ResolvedEntry(entry, best_gens, round(best_score / 100.0, 2), "fuzzy")

        return ResolvedEntry(entry, (), 0.0, "unresolved")
