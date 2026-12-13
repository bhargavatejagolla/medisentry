# MediSentry — Medication Intelligence Gap Analysis

**Repository snapshot:** supplied ZIP, 2026-12-13  
**Scope:** Phase 4.0 and Phase 4.1

| Area | Current state | Gap / risk | Priority | Planned response |
|---|---|---|---|---|
| Ingredient identity | ORM entity exists | Legacy terminology/class/safety fields still mixed into ingredient | High | Separate identity from terminology assertions and clinical rules; deprecate safely |
| Medication concept | ORM entity exists with typed fields | Version nullable; concept types overlap product level; unit semantics incomplete | Critical | Freeze concept semantics and version membership |
| Combination products | Many-to-many ingredient link exists | Strength basis and concentration semantics incomplete for complex combinations | Critical | Ingredient-specific strength component model |
| Product/brand | Product entity exists | Brand alias and product naming not fully governed | High | Product + alias + market/source identity contracts |
| Package | Free-text packaging description | Cannot query pack quantity/unit reliably | Medium | Structured package entity when supported by source data |
| Manufacturer | Entity exists | Global normalized-name uniqueness may conflate legal entities; one source field only | Medium | Jurisdiction-aware identity and provenance |
| Terminology | FK-backed identifier entity exists | Nullable catalogue version weakens uniqueness; identifier lifecycle/status absent | High | Version/source-scoped identifier contract |
| Provenance | Release metadata/checksum fields exist | No field-level source assertions/conflict workflow | Critical | Source record/assertion and staging review design |
| Catalogue ingestion | None found | No source adapters, validation reports, idempotency, dry-run or publish workflow | Critical | Build after architecture freeze |
| CSV adapter | In-memory loader exists | Duplicate normalized names silently overwrite | High | Collision detection and explicit conflict report; keep evaluator behavior compatible initially |
| Resolver | CSV-backed exact/fuzzy/phonetic resolver | No catalogue/product identity; phonetic fixed score; no strength/form compatibility | Critical | New resolver behind benchmarked interface; conservative states |
| Normalizer | Name-key normalization and narrow strength extraction | Removes clinically meaningful form/release tokens; does not parse combinations/concentrations | High | Lossless parser plus separate search key |
| Patient medication API | CRUD/history and nullable concept FK | No catalogue candidate/confirmation workflow; concept link not integrated in create/update contract | High | Separate clinician identity review workflow |
| Reconciliation | Reported list and clinician decisions | Links existing patient rows, not canonical products/concepts | High | Catalogue candidate search as an optional reviewed step |
| Frontend | Free-text entry, reconciliation, lifecycle and history | No catalogue autocomplete, candidate evidence or formulation comparison | High | Dedicated identity-review UI, retain free-text path |
| Assessment reproducibility | Existing reference version snapshot | Explicit catalogue release/concept evidence not yet captured | Critical | Add before resolver cutover |
| Safety separation | Safety CSVs and deterministic engine exist | Legacy ingredient model carries coarse renal/pregnancy flags | High | Keep safety rules separately versioned; do not treat flags as authoritative facts |
| Source policy | Docs mention ABDM/RxNorm | Conflicts with user's confirmed DrugSetu/openFDA/DailyMed/local dataset selection | Critical | Update source strategy; do not silently add sources |
| Verification | 6 focused tests pass in audit runtime | Full suite blocked by missing `jellyfish`; frontend/live DB not verified | High | Re-run in project environment and CI |

## Highest-risk issues to resolve first

1. **Identity semantics:** ingredient, clinical concept, marketed product and package must remain distinct.
2. **Combination strength:** do not represent all ingredients in a fixed-dose combination using one ambiguous concept-level strength.
3. **Version/provenance:** no published product/concept/identifier without a traceable source release and licence decision.
4. **No weak auto-confirmation:** phonetic or fuzzy similarity alone cannot confirm a medicine.
5. **Assessment reproducibility:** every assessment must retain the exact catalogue and safety-rule versions and resolved identity evidence used.
6. **Source governance:** DrugSetu terms and the Kaggle dataset licence must be reviewed before local replication/redistribution.

## Not a defect

The current resolver remaining CSV-backed during the transition is intentional and safer than prematurely switching clinical/evaluator behavior to an unpopulated or unvalidated catalogue. The gap is the missing migration plan and eventual benchmarked replacement, not the fact that the old adapter still exists.
