# MediSentry Theme System (Phase 1.7)

## Modes
- **Light**: Clean clinical off-white canvas (`#F4F8F8`), white surfaces, dark ink typography.
- **Dark**: Deep teal-navy workspace (`#081116`), layered surfaces, restrained borders.
- **System**: Live `prefers-color-scheme: dark` listener via `matchMedia`.

## Implementation
- **Zero-flicker init**: Inline script in `frontend/app/layout.tsx` sets `data-theme` on `<html>` before body paint.
- **Provider**: `frontend/components/theme/theme-provider.tsx` persists preference in `localStorage` (`medisentry:theme`) and syncs OS changes when `system` is active.
- **Header Switcher**: `frontend/components/layout/theme-toggle.tsx` exposes Light / Dark / System in the global header.
- **Semantic tokens**: All clinical components (`SeverityBadge`, `AlertCard`, `PolypharmacyPanel`, `PatientDetail`) consume `--severity-*` and `--status-*` tokens so contrast holds in both themes.
