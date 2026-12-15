# Phase 8.6 — Clinician UI Workflow

- From `PatientDocuments`, clicking **Review Rx** enqueues or opens a prescription job at `/patients/[id]/prescriptions/[jobId]/review`.
- Left pane renders the private signed-URL document with zoom, rotate, multi-page controls, and bounding-box highlight overlays.
- Right pane renders editable medication drafts, separated OCR/Extraction/Resolution confidence, ranked candidates, Phase 8.5 findings, prescription-level verification blockers, and immutable audit history.
