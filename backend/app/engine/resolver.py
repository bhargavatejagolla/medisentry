"""Medication identity resolution.

Tiered pipeline:
  1. exact generic
  2. exact brand
  3. fuzzy on generic + brand
  4. phonetic fallback

Confidence is computed from raw RapidFuzz score AND the margin between
top1 and top2. Thresholds are STARTING HYPOTHESES — calibrate them
on Day 1 against labelled examples.
"""
from __future__ import annotations

from dataclasses import dataclass

import jellyfish
from rapidfuzz import fuzz, process

from ..domain.reference import ReferenceData
from ..domain.schemas import Candidate, PatientMedicationInput, ResolvedMedication
from .normalizer import normalize_name

# ---- Thresholds (hypotheses; calibrate on labelled data) ----
CONFIDENCE_AUTO_ACCEPT = 0.92
CONFIDENCE_AMBIGUOUS = 0.75
FUZZY_MIN_SCORE = 60  # RapidFuzz WRatio floor before considering a candidate


@dataclass
class _CandidateRaw:
    med_id: str
    generic_name: str
    raw_score: float


def _compute_confidence(top1_score: float, top2_score: float | None) -> float:
    """Confidence = combination of raw similarity and margin.

    We deliberately do NOT call this a probability. It's a heuristic
    designed so that ambiguous cases fall below the auto-accept band.
    """
    base = top1_score / 100.0
    margin = (
        1.0
        if top2_score is None
        else min(1.0, max(0.0, (top1_score - top2_score) / 30.0))
    )
    return round(min(1.0, 0.7 * base + 0.3 * margin), 4)


def _phonetic_key(text: str) -> str:
    tokens = text.split()
    if not tokens:
        return ""
    return jellyfish.metaphone(tokens[0])


class MedicationResolver:
    def __init__(self, reference: ReferenceData) -> None:
        self.ref = reference

    # ---------- public ----------

    def resolve(
        self, med: PatientMedicationInput, input_index: int
    ) -> ResolvedMedication:
        raw = med.original_name
        normalized = normalize_name(raw)

        if not normalized:
            return ResolvedMedication(
                input_index=input_index,
                original_name=raw,
                method="unresolved",
            )

        # 1. exact generic
        if normalized in self.ref.generic_index:
            med_id = self.ref.generic_index[normalized]
            return self._build_exact(input_index, raw, med_id, "exact_generic")

        # 2. exact brand
        if normalized in self.ref.brand_index:
            med_id = self.ref.brand_index[normalized]
            return self._build_exact(input_index, raw, med_id, "exact_brand")

        # 2b. verified alias index (supports multi-candidate ambiguity detection)
        alias_targets = self.ref.alias_index.get(normalized)
        if alias_targets:
            if len(alias_targets) == 1:
                return self._build_exact(input_index, raw, alias_targets[0], "exact_alias")
            return ResolvedMedication(
                input_index=input_index,
                original_name=raw,
                confidence=0.80,
                candidates=[
                    Candidate(
                        med_id=mid,
                        generic_name=self.ref.medications[mid].generic_name,
                        raw_score=100.0,
                        confidence=0.80,
                    )
                    for mid in alias_targets
                    if mid in self.ref.medications
                ],
                ambiguity=True,
                method="unresolved",
            )

        # 3. fuzzy across generic + brand names
        candidates = self._fuzzy_candidates(normalized)
        if not candidates:
            return self._phonetic_fallback(input_index, raw, normalized)

        top1 = candidates[0]
        top2 = candidates[1].raw_score if len(candidates) > 1 else None
        confidence = _compute_confidence(top1.raw_score, top2)
        ambiguity = CONFIDENCE_AMBIGUOUS <= confidence < CONFIDENCE_AUTO_ACCEPT

        if confidence < CONFIDENCE_AMBIGUOUS:
            return ResolvedMedication(
                input_index=input_index,
                original_name=raw,
                confidence=confidence,
                candidates=[
                    Candidate(
                        med_id=c.med_id,
                        generic_name=c.generic_name,
                        raw_score=round(c.raw_score, 2),
                        confidence=_compute_confidence(c.raw_score, None),
                    )
                    for c in candidates[:3]
                ],
                ambiguity=True,
                method="unresolved",
            )

        return ResolvedMedication(
            input_index=input_index,
            original_name=raw,
            med_id=top1.med_id,
            generic_name=top1.generic_name,
            confidence=confidence,
            candidates=[
                Candidate(
                    med_id=c.med_id,
                    generic_name=c.generic_name,
                    raw_score=round(c.raw_score, 2),
                    confidence=_compute_confidence(c.raw_score, None),
                )
                for c in candidates[:3]
            ],
            ambiguity=ambiguity,
            method="fuzzy",
        )

    # ---------- internals ----------

    def _build_exact(
        self, input_index: int, raw: str, med_id: str, method: str
    ) -> ResolvedMedication:
        med = self.ref.medications[med_id]
        return ResolvedMedication(
            input_index=input_index,
            original_name=raw,
            med_id=med_id,
            generic_name=med.generic_name,
            confidence=1.0,
            candidates=[
                Candidate(
                    med_id=med_id,
                    generic_name=med.generic_name,
                    raw_score=100.0,
                    confidence=1.0,
                )
            ],
            ambiguity=False,
            method=method,
        )

    def _fuzzy_candidates(self, normalized: str) -> list[_CandidateRaw]:
        results: list[_CandidateRaw] = []
        seen: set[str] = set()

        # Search generics
        if self.ref.generic_names:
            for name, score, _ in process.extract(
                normalized,
                self.ref.generic_names,
                scorer=fuzz.WRatio,
                limit=5,
            ):
                if score < FUZZY_MIN_SCORE:
                    continue
                med_id = self.ref.generic_index.get(name)
                if med_id and med_id not in seen:
                    seen.add(med_id)
                    results.append(
                        _CandidateRaw(
                            med_id=med_id,
                            generic_name=self.ref.medications[med_id].generic_name,
                            raw_score=float(score),
                        )
                    )

        # Search brands
        if self.ref.brand_names:
            for name, score, _ in process.extract(
                normalized,
                self.ref.brand_names,
                scorer=fuzz.WRatio,
                limit=5,
            ):
                if score < FUZZY_MIN_SCORE:
                    continue
                med_id = self.ref.brand_index.get(name)
                if med_id and med_id not in seen:
                    seen.add(med_id)
                    results.append(
                        _CandidateRaw(
                            med_id=med_id,
                            generic_name=self.ref.medications[med_id].generic_name,
                            raw_score=float(score),
                        )
                    )

        results.sort(key=lambda c: c.raw_score, reverse=True)
        return results

    def _phonetic_fallback(
        self, input_index: int, raw: str, normalized: str
    ) -> ResolvedMedication:
        """Handwritten misspellings often survive phonetic but not raw similarity."""
        key = _phonetic_key(normalized)
        if not key:
            return ResolvedMedication(
                input_index=input_index,
                original_name=raw,
                method="unresolved",
            )

        matches: list[_CandidateRaw] = []
        for name, med_id in self.ref.generic_index.items():
            if _phonetic_key(name) == key:
                matches.append(
                    _CandidateRaw(
                        med_id=med_id,
                        generic_name=self.ref.medications[med_id].generic_name,
                        raw_score=85.0,
                    )
                )

        if not matches:
            return ResolvedMedication(
                input_index=input_index,
                original_name=raw,
                method="unresolved",
            )

        matches.sort(key=lambda c: c.raw_score, reverse=True)
        top = matches[0]
        confidence = 0.78

        return ResolvedMedication(
            input_index=input_index,
            original_name=raw,
            med_id=top.med_id,
            generic_name=top.generic_name,
            confidence=confidence,
            candidates=[
                Candidate(
                    med_id=c.med_id,
                    generic_name=c.generic_name,
                    raw_score=c.raw_score,
                    confidence=0.78,
                )
                for c in matches[:3]
            ],
            ambiguity=True,
            method="phonetic",
        )
