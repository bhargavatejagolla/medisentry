# Phase 6 Review Hardening Notes

## Scope

This review was performed against the uploaded `1b6a746` repository archive. It is a source-level review of the archive, not a live production or Supabase verification.

## Changes applied in this review

1. **RLS context before alert review writes**
   - `POST /alerts/{alert_id}/review` now binds the `alert.review` transaction context before the service performs its database operations.
   - This is required because the `alert_reviews` INSERT policy checks patient-level write access and the authenticated reviewer identity.
   - Previously, the service bound context only after committing, which is too late for the INSERT policy.

2. **RLS context before review-history reads**
   - `GET /alerts/{alert_id}/reviews` now binds the `alert.read` transaction context before reading the RLS-protected review rows.

3. **Least-privilege assignment directory**
   - Listing assignable members now requires `alert.review` rather than `alert.read`.
   - The member query returns only active organization members whose role has the `alert.review` permission, rather than every active organization member.

4. **Evidence effective-date handling**
   - Approved evidence with a future `effective_date` is now classified as `not_yet_effective`, not `current`.
   - The alert investigation UI displays this as a warning state.
   - Added a regression assertion for future-effective evidence.

5. **Patient-safe grouping and honest fatigue metrics**
   - Rule grouping is now scoped to patient + rule, so alerts for different patients are never merged into one group.
   - Metric names now describe patient-rule clusters and *potential* consolidation. The UI clarifies that this is display-only; no alert is suppressed.

6. **Resolution-rate semantics**
   - The dashboard resolution-rate numerator now counts only `resolved` alerts. `acknowledged` and `dismissed` alerts are not treated as resolved.

## Verification performed in this review

- `python -m compileall -q app` passed after the edits.
- The full backend pytest suite could not be collected in this review environment because the existing project dependency `jellyfish` is not installed. During the first collection attempt, a formatting error introduced while editing the evidence call was also detected and corrected; compileall passed after correction.
- Frontend typecheck/build could not be run because `frontend/node_modules` is not present in this review environment.
- No live Supabase migration or RLS/JWT test was run from this review environment.

## Remaining release gates (do not mark complete yet)

1. Run the full backend test suite in the project's pinned environment (`pip install -e '.[dev]'` or the repository's documented install command) and record the exact command/output.
2. Run frontend `npm ci`, `npm run typecheck`, and `npm run build`.
3. Add a PostgreSQL integration test using two real authenticated JWT identities to prove:
   - a reviewer with patient write access can create a review;
   - a read-only user cannot create a review;
   - a user without patient access cannot read review history or assignment history;
   - a user cannot enumerate assignable members without `alert.review`;
   - assignment INSERT identity must match the authenticated actor.
4. Optimize `/workqueue`: it currently loads all accessible alerts and filters/paginates in Python. Move filtering, ordering, and pagination into SQL; calculate cluster metrics with bounded aggregate queries. Grouped results should expose their own total counts and pagination semantics.
5. Reassessment queue currently detects timestamp changes to medication, observation, and condition records. Before describing it as continuous monitoring, add explicit tests for deletes, status transitions, backdated records, and timezone handling. It is a review trigger, not an automatic reassessment or clinical decision.
6. Verify that every dashboard metric has an explicit, documented numerator, denominator, time window, and status definition.
7. Keep clinical rules and evidence approval subject to clinical governance; technical tests do not establish clinical validity.

## Safety boundary

MediSentry remains clinical decision support for clinician review. It must not independently prescribe, stop, or change medication, and incomplete patient context must never be represented as a safe/negative assessment.
