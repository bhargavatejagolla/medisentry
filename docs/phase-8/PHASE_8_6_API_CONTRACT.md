# Phase 8.6 — Review API Contract

- `GET /patients/{patient_id}/prescription-jobs/{job_id}/review` (`document.read`)
- `GET /patients/{patient_id}/prescription-jobs/{job_id}/review/history` (`document.read`)
- `PATCH /patients/{patient_id}/prescription-jobs/{job_id}/drafts/{draft_id}/fields/{field_name}` (`patient.update`)
- `POST /patients/{patient_id}/prescription-jobs/{job_id}/drafts/{draft_id}/candidate` (`patient.update`)
- `POST /patients/{patient_id}/prescription-jobs/{job_id}/drafts/{draft_id}/decision` (`patient.update`)
- `POST /patients/{patient_id}/prescription-jobs/{job_id}/verification` (`patient.update`)
- `POST /patients/{patient_id}/prescription-jobs/{job_id}/request-reupload` (`patient.update`)
