# MediSentry — Phase 1.0 Frontend Audit & Target Architecture

**Project:** MediSentry (`bhargavatejagolla/medisentry`)  
**Scope:** Frontend architecture (`frontend/`) and FastAPI integration  
**Status:** Phase 1.0 Complete & Approved

---

## 1. Current Frontend Inventory (Verified on Workspace)
- **Framework**: Next.js 15.1.0 (App Router), React 19, TypeScript (`strict: true`)
- **Styling**: Tailwind CSS 4 (`@tailwindcss/postcss`), CSS custom properties in `app/globals.css`
- **Data & Validation**: TanStack Query 5 + Zod 3 (`lib/api.ts`, `lib/schemas.ts`)
- **Routes**:
  - `/` — Dashboard (`GET /patients`)
  - `/patients` — Patient list (`GET /patients`)
  - `/patients/[id]` — Patient details, medications, assessment history (`GET /patients/{id}`, `GET /assessments/patients/{id}/history`, `POST /assessments/patients/{id}`)
  - `/assessments/[id]` — Assessment summary, alerts, polypharmacy review (`GET /assessments/{id}`, `POST /alerts/{alert_id}/review`)
- **Components**: `AlertCard`, `EmptyState`, `MetricCard`, `Nav`, `PolypharmacyPanel`, `SampleLoader`, `SeverityBadge`

---

## 2. Findings & Technical Debt
1. **Shell & Navigation**: Simple top nav only exposes Dashboard & Patients; no collapsible workspace sidebar, breadcrumbs, or command palette.
2. **Theme & Visual Polish**: Dark-only token set; needs dual dark/light semantic tokens, subtle clinical glassmorphism surfaces (high readability/contrast), and smooth Framer Motion micro-interactions.
3. **Feedback & Accessibility**: Plain text loading states, `window.prompt()` for alert dismissal instead of an accessible modal/dialog, no shared toast/retry pattern, and tables need responsive overflow.
4. **Data & Query Layer**: Inline query keys (`['patients']`, `['assessment', id]`) and generic `Error` throws; should centralize query keys (`lib/query/`) and normalize typed FastAPI errors (`lib/api/`).
5. **Honest Integration Boundaries**: Backend currently has no dedicated notification, auth/profile, or global medication-search endpoints — UI for those areas must be staged honestly without fabricated data until Phase 2+.

---

## 3. Locked Target Frontend Architecture
```text
frontend/
├── app/
│   ├── (workspace)/          # Shared clinical shell + routes
│   ├── assessments/[id]/
│   ├── globals.css
│   ├── layout.tsx
│   ├── providers.tsx
│   ├── loading.tsx / error.tsx / not-found.tsx
├── components/
│   ├── ui/                   # Reusable primitives (shadcn/ui + Radix + Lucide)
│   ├── layout/               # Collapsible sidebar, header, breadcrumbs, command palette
│   ├── feedback/             # Skeletons, empty, error, toast/success states
│   ├── data-display/         # Responsive tables, metric cards, severity badges
│   └── forms/                # Shared form field patterns
├── features/                 # Domain-specific UI & hooks (patients, assessments, etc.)
├── lib/
│   ├── api/                  # Centralized FastAPI client & typed errors
│   ├── query/                # QueryClient & query-key factories
│   ├── schemas/              # Zod runtime validation boundaries
│   ├── constants/
│   ├── config/
│   └── utils/
└── hooks/ & types/
```

### Architecture Rules
- `lib/api/` is the **only** frontend layer that calls FastAPI; Zod validates every response.
- Clinical safety rules remain 100% in `backend/app/engine/`; UI never invents severity or clinical logic.
- No fake patient records, fake alerts, fake notifications, or fake metrics.
- Glassmorphism & Framer Motion animations must enhance clarity and feedback without reducing clinical contrast or slowing workflows.

---

## 4. Phase 1 Sub-Phase Sequence
- **1.0** Audit & Target Architecture (**Done**)
- **1.1** Design language & tokens (Dark/Light, clinical glassmorphism, typography, severity tokens, motion tokens)
- **1.2** Component foundation (`shadcn/ui` primitives, Lucide icons, accessible dialogs/tables/skeletons)
- **1.3** Application shell (collapsible sidebar, top bar, breadcrumbs)
- **1.4** Navigation architecture (honest route map, staged destinations clearly marked)
- **1.5** Header & global search / command palette (real API data)
- **1.6** Notification & profile controls (honest staged state until Phase 2 auth)
- **1.7** Theme system (dark/light/system, zero flicker)
- **1.8** Dashboard transformation (real API-derived command center)
- **1.9** Application feedback system (skeletons, errors, retries, toasts)
- **1.10** Responsive design & accessibility pass
- **1.11** Integration, Playwright/UI tests, build & release verification
