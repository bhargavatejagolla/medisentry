# MediSentry Component Foundation (Phase 1.2)

Token-backed, accessible `shadcn/ui`-style primitives built on Radix UI, Lucide icons, `class-variance-authority`, and Framer Motion.

## Primitives (`frontend/components/ui/`)
- `Button` (`primary`, `secondary`, `outline`, `ghost`, `destructive`, `link`, `icon`)
- `Input` (focus ring, disabled, read-only)
- `Badge` (`neutral`, `brand`, `success`, `warning`, `danger`, `info`) + `SeverityBadge` for clinical severities
- `Card` (`CardHeader`, `CardTitle`, `CardDescription`, `CardContent`, `CardFooter`, optional `glass` surface)
- `Dialog` (Radix modal with `.glass-panel`, overlay, close button, accessible title/description)
- `DropdownMenu` (items, checkbox items, labels, separators, submenus)
- `Tooltip` (accessible Radix tooltip)
- `Table` (responsive overflow wrapper + semantic table parts)
- `Skeleton`, `Label`, `Separator`

## Showcase
Run `npm run dev` in `frontend/` and visit `http://localhost:3000/components`.
