# MediSentry Search & Command Palette (Phase 1.5)

## Capabilities
- **Global shortcut**: `Ctrl + K` / `Cmd + K` or header Search button (desktop + mobile).
- **Real data only**: Queries `GET /patients` via shared TanStack Query key (`queryKeys.patients.all`).
- **Search targets**:
  - Patients (ID, age, eGFR, diagnoses, pregnancy status)
  - Medications recorded across patient histories (`original_name`, `resolved_med_id`, `status`)
  - Available workspace routes
- **Keyboard navigation**: `ArrowUp`, `ArrowDown`, `Enter`, `Escape`.
- **Feedback states**: Loading skeletons, API error with Retry button, empty-query state, no-results state, and `aria-live="polite"` announcements.

## Honest Backend Limitation
No dedicated medication catalogue search endpoint exists yet in FastAPI; medication search currently operates strictly over recorded patient medication histories without fabricating a catalogue.
