# Phase 8.5 — Completeness Rules (`completeness.v1`)

- Required core intake fields: `medication_name`, `strength`, `dose`, `frequency`.
- Optional fields: `route`, `duration`, `quantity`, `instructions`.
- States: `present`, `missing`, `uncertain`, `unreadable`, `conflicting`, `not_applicable`, `not_assessed`. Missing values are never inferred.
