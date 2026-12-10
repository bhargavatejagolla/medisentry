# MediSentry Design System

**Version:** 1.0  
**Status:** Phase 1.1 — Design language and design tokens  
**Product:** MediSentry — Clinical Medication Safety Intelligence Platform  
**Tagline:** *Every medication. Every change. Every risk. Accounted for.*

---

## 1. Visual Direction & Principles
1. **Trust before decoration** — Clinical hierarchy, provenance, and clear actions come first.
2. **Calm by default; urgent when warranted** — Quiet deep-teal/cyan clinical surfaces with controlled emphasis on high-severity alerts.
3. **Evidence is visible** — Severity, confidence, source, and suggested action are always legible.
4. **Colour is never the only signal** — Every severity badge and status indicator pairs colour with a text label and visual dot/icon.
5. **Consistent across themes** — Dark (`data-theme="dark"`) and Light (`data-theme="light"`) share identical semantic CSS variables in `frontend/app/globals.css`.
6. **Restrained clinical glassmorphism** — `.glass-panel` is reserved for floating headers, overlays, and command palettes so dense clinical tables remain razor-sharp.

---

## 2. Token Layers (`frontend/app/globals.css`)
- **Brand primitives**: `--brand-950` (`#07151a`) through `--brand-300` (`#83e0d2`)
- **Surfaces & text**: `--background`, `--surface`, `--surface-raised`, `--surface-overlay`, `--surface-sunken`, `--foreground`, `--foreground-muted`, `--foreground-subtle`, `--border`, `--border-strong`
- **Interactive**: `--primary`, `--primary-hover`, `--primary-active`, `--primary-foreground`, `--link`, `--focus-ring`
- **Clinical severity** (aligned with backend `Severity` enum): `--severity-high-*`, `--severity-moderate-*`, `--severity-low-*`, `--severity-review-*`, `--severity-info-*`
- **Medication lifecycle status** (separate from severity): `--status-active-*`, `--status-discontinued-*`, `--status-historical-*`, `--status-unknown-*`
- **Typography utilities**: `.type-display`, `.type-h1`, `.type-h2`, `.type-h3`, `.type-body`, `.type-small`, `.type-caption`, `.type-overline`, `.type-data`
- **Motion & accessibility**: `--duration-fast` (120ms), `--duration-normal` (200ms), `--duration-slow` (320ms), `--ease-standard`, `:focus-visible` ring, and `prefers-reduced-motion` reset.
