"use client";

import { useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import {
  AlertCircle,
  ArrowRight,
  CornerDownLeft,
  Pill,
  RefreshCw,
  Search,
  Users,
} from "lucide-react";
import { api } from "@/lib/api";
import { queryKeys } from "@/lib/query/keys";
import { NAV_SECTIONS } from "@/lib/navigation";
import { cn } from "@/lib/utils";
import {
  Badge,
  Button,
  Dialog,
  DialogContent,
  DialogDescription,
  DialogTitle,
  Input,
  Skeleton,
} from "@/components/ui";

interface SearchResultItem {
  id: string;
  kind: "patient" | "medication" | "route";
  title: string;
  subtitle: string;
  href: string;
  badge?: string;
}

export function CommandPalette({
  open,
  onOpenChange,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const router = useRouter();
  const [query, setQuery] = useState("");
  const [activeIndex, setActiveIndex] = useState(0);

  const patientsQuery = useQuery({
    queryKey: queryKeys.patients.all,
    queryFn: () => api.listPatients(),
    enabled: open,
  });

  // Reset state when dialog opens/closes
  useEffect(() => {
    if (!open) {
      void Promise.resolve().then(() => {
        setQuery("");
        setActiveIndex(0);
      });
    }
  }, [open]);

  const results = useMemo<SearchResultItem[]>(() => {
    const q = query.trim().toLowerCase();
    const patients = patientsQuery.data ?? [];
    const items: SearchResultItem[] = [];

    // 1. Real patients (from GET /patients)
    for (const p of patients) {
      const diagText = p.diagnoses.join(", ");
      const searchable = [
        p.id,
        p.age !== null ? `${p.age}y` : "",
        p.egfr !== null ? `egfr ${p.egfr}` : "",
        diagText,
        p.pregnant ? "pregnant" : "",
      ]
        .join(" ")
        .toLowerCase();

      if (!q || searchable.includes(q)) {
        items.push({
          id: `patient-${p.id}`,
          kind: "patient",
          title: `Patient · ${p.age ?? "?"}y${p.pregnant ? " · Pregnant" : ""}`,
          subtitle: `ID ${p.id.slice(0, 8)} · eGFR ${p.egfr ?? "—"} · ${diagText || "no diagnoses"}`,
          href: `/patients/${p.id}`,
          badge: `${p.medications.length} meds`,
        });
      }
    }

    // 2. Real medications across recorded patient histories
    if (q) {
      for (const p of patients) {
        for (const m of p.medications) {
          const medSearch = `${m.original_name} ${m.resolved_med_id ?? ""} ${m.status}`.toLowerCase();
          if (medSearch.includes(q)) {
            items.push({
              id: `med-${p.id}-${m.id}`,
              kind: "medication",
              title: m.original_name,
              subtitle: `Patient ${p.age ?? "?"}y (${p.id.slice(0, 8)}) · ${
                m.resolved_med_id ? `Resolved: ${m.resolved_med_id}` : "Unresolved"
              }`,
              href: `/patients/${p.id}`,
              badge: m.status,
            });
          }
        }
      }
    }

    // 3. Available workspace routes
    const availableRoutes = NAV_SECTIONS.flatMap((s) => s.items).filter(
      (i) => i.available
    );
    for (const r of availableRoutes) {
      if (!q || r.label.toLowerCase().includes(q)) {
        items.push({
          id: `route-${r.id}`,
          kind: "route",
          title: r.label,
          subtitle: `Navigate to ${r.href}`,
          href: r.href,
          badge: "Page",
        });
      }
    }

    return items.slice(0, 12);
  }, [query, patientsQuery.data]);

  // Keep activeIndex in bounds
  useEffect(() => {
    void Promise.resolve().then(() => setActiveIndex(0));
  }, [query, results.length]);

  const selectItem = (item: SearchResultItem) => {
    onOpenChange(false);
    router.push(item.href);
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      if (results.length > 0) {
        setActiveIndex((prev) => (prev + 1) % results.length);
      }
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      if (results.length > 0) {
        setActiveIndex((prev) => (prev - 1 + results.length) % results.length);
      }
    } else if (e.key === "Enter" && results[activeIndex]) {
      e.preventDefault();
      selectItem(results[activeIndex]);
    }
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-xl gap-0 overflow-hidden p-0">
        <DialogTitle className="sr-only">Global clinical search</DialogTitle>
        <DialogDescription className="sr-only">
          Search recorded patients, patient medications, diagnoses, and available routes.
        </DialogDescription>

        {/* Search Input Bar */}
        <div className="flex items-center gap-2.5 border-b border-[var(--border)] px-4 py-3 pr-11">
          <Search className="h-4 w-4 shrink-0 text-[var(--foreground-muted)]" />
          <Input
            autoFocus
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Search patient ID, diagnosis, or recorded medication..."
            aria-label="Search patients, diagnoses, and medications"
            className="h-8 border-0 bg-transparent px-0 shadow-none focus-visible:ring-0"
          />
        </div>

        {/* Screen reader status */}
        <div className="sr-only" aria-live="polite">
          {patientsQuery.isLoading
            ? "Loading patient records"
            : `${results.length} results available`}
        </div>

        {/* Results Body */}
        <div className="max-h-80 overflow-y-auto p-2">
          {patientsQuery.isLoading && (
            <div className="space-y-2 p-2">
              <Skeleton className="h-11 w-full" />
              <Skeleton className="h-11 w-full" />
              <Skeleton className="h-11 w-full" />
            </div>
          )}

          {patientsQuery.error && (
            <div className="flex flex-col items-center gap-2.5 p-6 text-center">
              <AlertCircle className="h-6 w-6 text-[var(--danger)]" />
              <div className="text-sm font-medium text-[var(--foreground)]">
                Unable to reach backend for live search
              </div>
              <div className="type-small text-[var(--foreground-muted)]">
                {(patientsQuery.error as Error).message}
              </div>
              <Button
                variant="secondary"
                size="sm"
                onClick={() => patientsQuery.refetch()}
              >
                <RefreshCw className="h-3.5 w-3.5" />
                Retry
              </Button>
            </div>
          )}

          {!patientsQuery.isLoading && !patientsQuery.error && results.length === 0 && (
            <div className="p-6 text-center">
              <div className="text-sm font-medium text-[var(--foreground)]">
                No matching records found
              </div>
              <div className="type-small mt-1 text-[var(--foreground-muted)]">
                {query.trim()
                  ? `No patients, diagnoses, or recorded medications matched "${query.trim()}".`
                  : "No patients in the database yet."}
              </div>
            </div>
          )}

          {!patientsQuery.isLoading && !patientsQuery.error && results.length > 0 && (
            <ul role="listbox" aria-label="Search results" className="space-y-1">
              {results.map((item, idx) => {
                const isActive = idx === activeIndex;
                return (
                  <li
                    key={item.id}
                    role="option"
                    aria-selected={isActive}
                  >
                    <button
                      type="button"
                      onClick={() => selectItem(item)}
                      onMouseEnter={() => setActiveIndex(idx)}
                      className={cn(
                        "flex w-full items-center gap-3 rounded-[var(--radius-md)] px-3 py-2.5 text-left transition-colors",
                        isActive
                          ? "bg-[var(--brand-800)]/70 text-[var(--foreground)]"
                          : "text-[var(--foreground-muted)] hover:bg-[var(--surface-raised)]"
                      )}
                    >
                      <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-[var(--radius-sm)] border border-[var(--border)] bg-[var(--surface-sunken)]">
                        {item.kind === "patient" ? (
                          <Users className="h-3.5 w-3.5 text-[var(--primary)]" />
                        ) : item.kind === "medication" ? (
                          <Pill className="h-3.5 w-3.5 text-[var(--brand-300)]" />
                        ) : (
                          <ArrowRight className="h-3.5 w-3.5 text-[var(--foreground-muted)]" />
                        )}
                      </span>
                      <div className="min-w-0 flex-1">
                        <div className="truncate text-sm font-medium text-[var(--foreground)]">
                          {item.title}
                        </div>
                        <div className="truncate text-xs text-[var(--foreground-muted)]">
                          {item.subtitle}
                        </div>
                      </div>
                      {item.badge && (
                        <Badge variant="neutral" className="shrink-0">
                          {item.badge}
                        </Badge>
                      )}
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </div>

        {/* Footer Hints */}
        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[var(--border)] bg-[var(--surface-sunken)] px-4 py-2 text-[11px] text-[var(--foreground-subtle)]">
          <span>
            Searches live <code className="text-[var(--foreground-muted)]">GET /patients</code> records
          </span>
          <span className="hidden items-center gap-2 sm:inline-flex">
            <span>↑↓ Navigate</span>
            <span className="inline-flex items-center gap-0.5">
              <CornerDownLeft className="h-3 w-3" /> Open
            </span>
            <span>Esc Close</span>
          </span>
        </div>
      </DialogContent>
    </Dialog>
  );
}
