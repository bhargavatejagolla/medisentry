# Phase 8.7 — RAG Governance

- `reference_retriever.py` queries a local, versioned, reviewed terminology & reconciliation policy store (`ref-abbr-freq-v1`, `ref-recon-strength-v1`, `ref-recon-hist-v1`), completely isolated from `backend/app/h4/`.
