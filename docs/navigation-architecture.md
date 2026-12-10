# MediSentry Navigation Architecture (Phase 1.4)

Navigation reflects **actual implemented capabilities** — never dead links or fabricated pages.

## Route Map
| Section | Destination | Route | Status |
|---|---|---|---|
| **Workspace** | Overview | `/` | Available |
| **Workspace** | Patients | `/patients` (+ `/patients/[id]`) | Available |
| **Workspace** | Medications | `/medications` | Planned (`aria-disabled`) |
| **Workspace** | Safety Intelligence | `/safety` | Planned (`aria-disabled`) |
| **Workspace** | Reviews | `/reviews` | Planned (`aria-disabled`) |
| **Workspace** | Monitoring | `/monitoring` | Planned (`aria-disabled`) |
| **Workspace** | Analytics | `/analytics` | Planned (`aria-disabled`) |
| **Administration** | Administration | `/settings` | Planned (`aria-disabled`) |
| **Administration** | UI Showcase | `/components` | Available |

## Rules
- **Overview** activates only on `/`.
- **Patients** activates on `/patients` and nested `/patients/[id]`.
- **Assessment** detail pages (`/assessments/[id]`) are contextual routes; they do not falsely highlight unrelated sidebar items, and breadcrumbs display `Record` instead of raw record IDs.
