"use client";

import { useState } from "react";
import { motion } from "framer-motion";
import {
  Activity,
  AlertTriangle,
  ChevronDown,
  Info,
  Search,
  ShieldCheck,
} from "lucide-react";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
  DropdownMenu,
  DropdownMenuCheckboxItem,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
  Input,
  Label,
  Separator,
  Skeleton,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from "@/components/ui";
import { SeverityBadge } from "@/components/severity-badge";

const ILLUSTRATIVE_ROWS = [
  {
    entered: "Warf 5mg",
    resolved: "Warfarin (MED002)",
    confidence: "1.00",
    status: "active",
    severity: "high" as const,
  },
  {
    entered: "Metfornin 500mg",
    resolved: "Metformin (MED001)",
    confidence: "0.89",
    status: "active",
    severity: "moderate" as const,
  },
  {
    entered: "Unknown-Pill",
    resolved: "Unresolved",
    confidence: "0.00",
    status: "unknown",
    severity: "review_recommended" as const,
  },
];

export default function ComponentsShowcasePage() {
  const [query, setQuery] = useState("");
  const [dialogOpen, setDialogOpen] = useState(false);
  const [showLow, setShowLow] = useState(false);
  const [lastAction, setLastAction] = useState("None yet");

  return (
    <TooltipProvider>
      <motion.div
        initial={{ opacity: 0, y: 6 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.2 }}
        className="space-y-8"
      >
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <p className="type-overline text-[var(--primary)]">
              Phase 1.2 · Component Foundation
            </p>
            <h1 className="type-h1 mt-1">MediSentry UI Component Showcase</h1>
            <p className="type-small mt-1 text-[var(--foreground-muted)]">
              Token-backed Radix + shadcn/ui primitives. Any medication rows below
              are illustrative examples only — not live clinical data.
            </p>
          </div>
          <Badge variant="info">
            <ShieldCheck className="h-3.5 w-3.5" />
            Illustrative showcase
          </Badge>
        </div>

        <Separator />

        {/* Buttons & Badges */}
        <div className="grid gap-6 md:grid-cols-2">
          <Card>
            <CardHeader>
              <CardTitle>Buttons</CardTitle>
              <CardDescription>
                Consistent interactive states, icons, and focus rings.
              </CardDescription>
            </CardHeader>
            <CardContent className="flex flex-wrap gap-2.5">
              <Button variant="primary">Primary</Button>
              <Button variant="secondary">Secondary</Button>
              <Button variant="outline">Outline</Button>
              <Button variant="ghost">Ghost</Button>
              <Button variant="destructive">Destructive</Button>
              <Button variant="link">Link action</Button>
              <Button variant="secondary" size="icon" aria-label="Activity">
                <Activity className="h-4 w-4" />
              </Button>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Clinical Severity & Status Badges</CardTitle>
              <CardDescription>
                Severity always pairs colour with text and visual indicator.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-3">
              <div className="flex flex-wrap gap-2">
                <SeverityBadge severity="high" />
                <SeverityBadge severity="moderate" />
                <SeverityBadge severity="low" />
                <SeverityBadge severity="review_recommended" />
                <SeverityBadge severity="info" />
              </div>
              <Separator />
              <div className="flex flex-wrap gap-2">
                <Badge variant="brand">Brand</Badge>
                <Badge variant="success">Active</Badge>
                <Badge variant="warning">Pending</Badge>
                <Badge variant="danger">Unresolved</Badge>
                <Badge variant="neutral">Historical</Badge>
              </div>
            </CardContent>
          </Card>
        </div>

        {/* Inputs, Dialog, Dropdown, Tooltip */}
        <div className="grid gap-6 md:grid-cols-2">
          <Card>
            <CardHeader>
              <CardTitle>Inputs & Form Primitives</CardTitle>
              <CardDescription>
                Controlled, read-only, and disabled input states.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="space-y-1.5">
                <Label htmlFor="med-filter">Filter illustrative rows</Label>
                <div className="relative">
                  <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-[var(--foreground-subtle)]" />
                  <Input
                    id="med-filter"
                    value={query}
                    onChange={(e) => setQuery(e.target.value)}
                    placeholder="Type a drug name (e.g. Warf)..."
                    className="pl-9"
                  />
                </div>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div className="space-y-1.5">
                  <Label htmlFor="ro-input">Read-only reference</Label>
                  <Input id="ro-input" value="Reference v1" readOnly />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="dis-input">Disabled field</Label>
                  <Input id="dis-input" value="Locked" disabled />
                </div>
              </div>
            </CardContent>
          </Card>

          <Card glass>
            <CardHeader>
              <CardTitle>Interactive Overlays (Glassmorphic)</CardTitle>
              <CardDescription>
                Accessible Radix Dialog, DropdownMenu, and Tooltip.
              </CardDescription>
            </CardHeader>
            <CardContent className="flex flex-wrap items-center gap-3">
              <Dialog open={dialogOpen} onOpenChange={setDialogOpen}>
                <DialogTrigger asChild>
                  <Button variant="primary">
                    <AlertTriangle className="h-4 w-4" />
                    Open review dialog
                  </Button>
                </DialogTrigger>
                <DialogContent>
                  <DialogHeader>
                    <DialogTitle>Confirm alert dismissal</DialogTitle>
                    <DialogDescription>
                      Replaces browser prompt() with an accessible modal. A
                      clinician decides whether to dismiss this finding.
                    </DialogDescription>
                  </DialogHeader>
                  <div className="space-y-1.5">
                    <Label htmlFor="dismiss-reason">Clinical rationale</Label>
                    <Input
                      id="dismiss-reason"
                      placeholder="e.g., Patient already discontinued NSAID..."
                    />
                  </div>
                  <DialogFooter>
                    <Button
                      variant="secondary"
                      onClick={() => setDialogOpen(false)}
                    >
                      Cancel
                    </Button>
                    <Button
                      variant="primary"
                      onClick={() => {
                        setLastAction("Dialog confirmed");
                        setDialogOpen(false);
                      }}
                    >
                      Confirm
                    </Button>
                  </DialogFooter>
                </DialogContent>
              </Dialog>

              <DropdownMenu>
                <DropdownMenuTrigger asChild>
                  <Button variant="secondary">
                    Actions
                    <ChevronDown className="h-4 w-4" />
                  </Button>
                </DropdownMenuTrigger>
                <DropdownMenuContent align="start">
                  <DropdownMenuLabel>Clinician review</DropdownMenuLabel>
                  <DropdownMenuItem
                    onSelect={() => setLastAction("Acknowledged")}
                  >
                    Acknowledge alert
                  </DropdownMenuItem>
                  <DropdownMenuItem onSelect={() => setLastAction("Escalated")}>
                    Escalate to specialist
                  </DropdownMenuItem>
                  <DropdownMenuSeparator />
                  <DropdownMenuCheckboxItem
                    checked={showLow}
                    onCheckedChange={(v) => setShowLow(Boolean(v))}
                  >
                    Show low-severity tail
                  </DropdownMenuCheckboxItem>
                </DropdownMenuContent>
              </DropdownMenu>

              <Tooltip>
                <TooltipTrigger asChild>
                  <Button variant="outline" size="icon" aria-label="Confidence info">
                    <Info className="h-4 w-4" />
                  </Button>
                </TooltipTrigger>
                <TooltipContent>
                  Match confidence reflects RapidFuzz + phonetic certainty, not
                  clinical severity.
                </TooltipContent>
              </Tooltip>
            </CardContent>
            <CardFooter className="text-xs text-[var(--foreground-muted)]">
              Last overlay interaction: <strong className="text-[var(--foreground)]">{lastAction}</strong>
            </CardFooter>
          </Card>
        </div>

        {/* Table & Skeleton */}
        <div className="grid gap-6 lg:grid-cols-3">
          <div className="lg:col-span-2">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>As entered (illustrative)</TableHead>
                  <TableHead>Resolved to</TableHead>
                  <TableHead>Confidence</TableHead>
                  <TableHead>Severity</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {ILLUSTRATIVE_ROWS.filter((r) =>
                  r.entered.toLowerCase().includes(query.toLowerCase())
                ).map((row) => (
                  <TableRow key={row.entered}>
                    <TableCell className="font-medium">{row.entered}</TableCell>
                    <TableCell className="text-[var(--foreground-muted)]">
                      {row.resolved}
                    </TableCell>
                    <TableCell className="type-data">{row.confidence}</TableCell>
                    <TableCell>
                      <SeverityBadge severity={row.severity} />
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>

          <Card>
            <CardHeader>
              <CardTitle>Loading Skeletons</CardTitle>
              <CardDescription>Shared placeholder rhythm.</CardDescription>
            </CardHeader>
            <CardContent className="space-y-3">
              <Skeleton className="h-5 w-2/3" />
              <Skeleton className="h-4 w-full" />
              <Skeleton className="h-4 w-5/6" />
              <div className="flex gap-2 pt-2">
                <Skeleton className="h-8 w-20" />
                <Skeleton className="h-8 w-20" />
              </div>
            </CardContent>
          </Card>
        </div>
      </motion.div>
    </TooltipProvider>
  );
}
