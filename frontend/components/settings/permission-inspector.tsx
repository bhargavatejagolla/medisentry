"use client";

import { useEffect, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  GitCompareArrows,
  Lock,
  Search,
  Shield,
  ShieldAlert,
  XCircle,
} from "lucide-react";
import { ApiError } from "@/lib/api";
import {
  permissionIntelligenceApi,
  type PermissionIntelligenceItem,
  type RoleCatalogueItem,
} from "@/lib/api/permission-intelligence-api";
import { ErrorPanel } from "@/components/feedback/error-panel";

type GrantFilter = "all" | "granted" | "ungranted";
type RiskFilter = "all" | "critical" | "high" | "medium" | "low";

const RISK_BADGE_STYLES: Record<string, string> = {
  critical: "border-red-500/40 bg-red-500/15 text-red-400",
  high: "border-amber-500/40 bg-amber-500/15 text-amber-300",
  medium: "border-sky-500/40 bg-sky-500/15 text-sky-300",
  low: "border-[var(--border)] bg-[var(--surface-sunken)] text-[var(--foreground-muted)]",
};

function toApiError(err: unknown, fallback: string): ApiError | null {
  if (!err) return null;
  if (err instanceof ApiError) return err;
  return new ApiError(500, fallback);
}

export function PermissionInspector({
  organizationId,
  canInspect,
}: {
  organizationId: string | undefined;
  canInspect: boolean;
}) {
  const [selectedRoleKey, setSelectedRoleKey] = useState<string>("");
  const [compareMode, setCompareMode] = useState(false);
  const [compareRoleKey, setCompareRoleKey] = useState<string>("");
  const [searchQuery, setSearchQuery] = useState("");
  const [categoryFilter, setCategoryFilter] = useState<string>("all");
  const [riskFilter, setRiskFilter] = useState<RiskFilter>("all");
  const [grantFilter, setGrantFilter] = useState<GrantFilter>("all");
  const [protectedOnly, setProtectedOnly] = useState(false);
  const [collapsedCategories, setCollapsedCategories] = useState<Record<string, boolean>>({});

  const catalogueQ = useQuery({
    queryKey: ["role-catalogue-inspector", organizationId ?? "none"],
    queryFn: () => permissionIntelligenceApi.listCatalogue(true),
    enabled: Boolean(organizationId) && canInspect,
  });

  const roles: RoleCatalogueItem[] = useMemo(() => catalogueQ.data ?? [], [catalogueQ.data]);

  useEffect(() => {
    if (roles.length === 0) return;
    void Promise.resolve().then(() => {
      if (!selectedRoleKey || !roles.some((r) => r.key === selectedRoleKey)) {
        const defaultRole = roles.find((r) => r.key === "clinician") ?? roles[0];
        setSelectedRoleKey(defaultRole.key);
      }
      if (!compareRoleKey || !roles.some((r) => r.key === compareRoleKey)) {
        const fallbackCompare =
          roles.find((r) => r.key === "pharmacist") ??
          roles.find((r) => r.key !== selectedRoleKey) ??
          roles[0];
        setCompareRoleKey(fallbackCompare.key);
      }
    });
  }, [roles, selectedRoleKey, compareRoleKey]);

  const roleDetailQ = useQuery({
    queryKey: ["role-permissions-detail", organizationId ?? "none", selectedRoleKey],
    queryFn: () => permissionIntelligenceApi.getRolePermissions(selectedRoleKey),
    enabled: Boolean(organizationId) && canInspect && Boolean(selectedRoleKey),
  });

  const compareDetailQ = useQuery({
    queryKey: ["role-permissions-detail", organizationId ?? "none", compareRoleKey],
    queryFn: () => permissionIntelligenceApi.getRolePermissions(compareRoleKey),
    enabled:
      Boolean(organizationId) &&
      canInspect &&
      compareMode &&
      Boolean(compareRoleKey),
  });

  const detail = roleDetailQ.data;
  const compareDetail = compareDetailQ.data;

  const categories = useMemo(() => {
    if (!detail) return [];
    return Array.from(new Set(detail.permissions.map((p) => p.category))).sort();
  }, [detail]);

  const filteredPermissions = useMemo(() => {
    if (!detail) return [];
    const q = searchQuery.trim().toLowerCase();
    return detail.permissions.filter((p) => {
      if (categoryFilter !== "all" && p.category !== categoryFilter) return false;
      if (riskFilter !== "all" && p.risk_level !== riskFilter) return false;
      if (grantFilter === "granted" && !p.granted) return false;
      if (grantFilter === "ungranted" && p.granted) return false;
      if (protectedOnly && !p.protected) return false;
      if (!q) return true;
      return (
        p.key.toLowerCase().includes(q) ||
        p.description.toLowerCase().includes(q) ||
        p.category.toLowerCase().includes(q)
      );
    });
  }, [detail, searchQuery, categoryFilter, riskFilter, grantFilter, protectedOnly]);

  const groupedPermissions = useMemo(() => {
    const groups = new Map<string, PermissionIntelligenceItem[]>();
    for (const item of filteredPermissions) {
      const list = groups.get(item.category) ?? [];
      list.push(item);
      groups.set(item.category, list);
    }
    return Array.from(groups.entries()).sort(([a], [b]) => a.localeCompare(b));
  }, [filteredPermissions]);

  const comparison = useMemo(() => {
    if (!detail || !compareDetail) return null;
    const grantedA = new Map(
      detail.permissions.filter((p) => p.granted).map((p) => [p.key, p]),
    );
    const grantedB = new Map(
      compareDetail.permissions.filter((p) => p.granted).map((p) => [p.key, p]),
    );
    const shared: PermissionIntelligenceItem[] = [];
    const onlyA: PermissionIntelligenceItem[] = [];
    const onlyB: PermissionIntelligenceItem[] = [];

    for (const [key, item] of grantedA.entries()) {
      if (grantedB.has(key)) shared.push(item);
      else onlyA.push(item);
    }
    for (const [key, item] of grantedB.entries()) {
      if (!grantedA.has(key)) onlyB.push(item);
    }
    return {
      shared: shared.sort((a, b) => a.key.localeCompare(b.key)),
      onlyA: onlyA.sort((a, b) => a.key.localeCompare(b.key)),
      onlyB: onlyB.sort((a, b) => a.key.localeCompare(b.key)),
    };
  }, [detail, compareDetail]);

  if (!canInspect) {
    return (
      <section className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5">
        <div className="flex items-center gap-2 text-sm font-semibold">
          <Shield className="h-4 w-4 text-[var(--primary)]" />
          Permission Inspector
        </div>
        <p className="mt-2 text-xs text-[var(--foreground-muted)]">
          Permission inspection requires <code>membership.read</code> authority in this organization.
        </p>
      </section>
    );
  }

  if (!organizationId) {
    return null;
  }

  const catalogueError = toApiError(catalogueQ.error, "Failed to load role catalogue.");
  const detailError = toApiError(roleDetailQ.error, "Failed to load role permissions.");
  const compareError = toApiError(compareDetailQ.error, "Failed to load comparison role permissions.");

  return (
    <section
      aria-label="Permission Inspector"
      className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5 space-y-5"
    >
      {/* Header */}
      <div className="flex flex-wrap items-start justify-between gap-4 border-b border-[var(--border)] pb-4">
        <div className="space-y-1">
          <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-[var(--primary)]">
            <Shield className="h-3.5 w-3.5" />
            Read-Only RBAC Intelligence
          </div>
          <h2 className="text-lg font-semibold">Permission Inspector</h2>
          <p className="text-xs text-[var(--foreground-muted)]">
            Live PostgreSQL role-template grants (<code>role_permissions</code>). Role templates are platform-wide;
            staff assignments are scoped to your active organization.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <div className="flex items-center gap-3 rounded-lg border border-[var(--border)] bg-[var(--background)] px-3 py-1.5 text-xs">
            <span>
              <strong>{roles.length}</strong> Roles
            </span>
            <span className="text-[var(--border)]">|</span>
            <span>
              <strong>{detail?.summary.total_registered_permissions ?? "—"}</strong> Permissions
            </span>
            <span className="text-[var(--border)]">|</span>
            <span className="text-[var(--primary)] font-medium">Live PostgreSQL</span>
          </div>
          <button
            type="button"
            aria-pressed={compareMode}
            onClick={() => setCompareMode((prev) => !prev)}
            className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-medium transition ${
              compareMode
                ? "border-[var(--primary)] bg-[var(--primary)]/15 text-[var(--primary)]"
                : "border-[var(--border)] hover:bg-[var(--surface-sunken)]"
            }`}
          >
            <GitCompareArrows className="h-3.5 w-3.5" />
            {compareMode ? "Exit Compare" : "Compare Two Roles"}
          </button>
        </div>
      </div>

      {/* Role Catalogue Selector */}
      {catalogueQ.isLoading ? (
        <div className="grid gap-2 sm:grid-cols-3 lg:grid-cols-4">
          {Array.from({ length: 8 }).map((_, i) => (
            <div
              key={i}
              className="h-16 animate-pulse rounded-lg border border-[var(--border)] bg-[var(--surface-sunken)]"
            />
          ))}
        </div>
      ) : catalogueError ? (
        <ErrorPanel error={catalogueError} onRetry={() => void catalogueQ.refetch()} />
      ) : roles.length === 0 ? (
        <p className="text-xs text-[var(--foreground-muted)]">No roles found in the database registry.</p>
      ) : (
        <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4" role="tablist" aria-label="Role Catalogue">
          {roles.map((r) => {
            const active = r.key === selectedRoleKey;
            return (
              <button
                key={r.key}
                type="button"
                role="tab"
                aria-selected={active}
                onClick={() => setSelectedRoleKey(r.key)}
                className={`rounded-lg border p-3 text-left transition ${
                  active
                    ? "border-[var(--primary)] bg-[var(--primary)]/10"
                    : "border-[var(--border)] hover:bg-[var(--surface-sunken)]"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-sm font-medium">{r.name}</span>
                  <span
                    className={`rounded px-1.5 py-0.5 text-[10px] font-medium ${
                      r.assignable
                        ? "bg-emerald-500/15 text-emerald-300"
                        : "bg-amber-500/15 text-amber-300"
                    }`}
                  >
                    {r.assignable ? "Assignable" : "Reserved"}
                  </span>
                </div>
                <div className="mt-1 text-[11px] text-[var(--foreground-muted)]">
                  {r.category} · {r.audience}
                </div>
              </button>
            );
          })}
        </div>
      )}

      {/* Selected Role Detail OR Two-Role Comparison */}
      {detailError ? (
        <ErrorPanel error={detailError} onRetry={() => void roleDetailQ.refetch()} />
      ) : roleDetailQ.isLoading ? (
        <div className="space-y-2">
          {Array.from({ length: 4 }).map((_, idx) => (
            <div
              key={idx}
              className="h-14 animate-pulse rounded-lg border border-[var(--border)] bg-[var(--surface-sunken)]"
            />
          ))}
        </div>
      ) : detail ? (
        compareMode ? (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center gap-3 rounded-lg border border-[var(--border)] bg-[var(--background)] p-3 text-xs">
              <div className="flex items-center gap-2">
                <span className="text-[var(--foreground-muted)]">Role A:</span>
                <select
                  aria-label="Compare Role A"
                  value={selectedRoleKey}
                  onChange={(e) => setSelectedRoleKey(e.target.value)}
                  className="rounded border border-[var(--border)] bg-[var(--surface)] px-2.5 py-1 text-xs"
                >
                  {roles.map((r) => (
                    <option key={r.key} value={r.key}>
                      {r.name} ({r.assignable ? "Assignable" : "Reserved"})
                    </option>
                  ))}
                </select>
              </div>
              <span className="text-[var(--foreground-muted)]">vs</span>
              <div className="flex items-center gap-2">
                <span className="text-[var(--foreground-muted)]">Role B:</span>
                <select
                  aria-label="Compare Role B"
                  value={compareRoleKey}
                  onChange={(e) => setCompareRoleKey(e.target.value)}
                  className="rounded border border-[var(--border)] bg-[var(--surface)] px-2.5 py-1 text-xs"
                >
                  {roles.map((r) => (
                    <option key={r.key} value={r.key}>
                      {r.name} ({r.assignable ? "Assignable" : "Reserved"})
                    </option>
                  ))}
                </select>
              </div>
            </div>

            {compareError ? (
              <ErrorPanel error={compareError} onRetry={() => void compareDetailQ.refetch()} />
            ) : compareDetailQ.isLoading || !comparison || !compareDetail ? (
              <div className="h-32 animate-pulse rounded-lg border border-[var(--border)] bg-[var(--surface-sunken)]" />
            ) : (
              <div className="space-y-4">
                <div className="grid gap-3 sm:grid-cols-3 text-xs">
                  <div className="rounded-lg border border-[var(--border)] p-3">
                    <div className="text-[var(--foreground-muted)]">Shared Granted</div>
                    <div className="mt-1 text-xl font-semibold">{comparison.shared.length}</div>
                  </div>
                  <div className="rounded-lg border border-[var(--border)] p-3">
                    <div className="text-[var(--foreground-muted)]">Exclusive to {detail.role.name}</div>
                    <div className="mt-1 text-xl font-semibold text-sky-300">{comparison.onlyA.length}</div>
                    <div className="text-[11px] text-[var(--foreground-muted)]">
                      High/Critical: {detail.summary.high_risk_permission_count} · Protected:{" "}
                      {detail.summary.sensitive_permission_count}
                    </div>
                  </div>
                  <div className="rounded-lg border border-[var(--border)] p-3">
                    <div className="text-[var(--foreground-muted)]">Exclusive to {compareDetail.role.name}</div>
                    <div className="mt-1 text-xl font-semibold text-amber-300">{comparison.onlyB.length}</div>
                    <div className="text-[11px] text-[var(--foreground-muted)]">
                      High/Critical: {compareDetail.summary.high_risk_permission_count} · Protected:{" "}
                      {compareDetail.summary.sensitive_permission_count}
                    </div>
                  </div>
                </div>

                <div className="grid gap-4 lg:grid-cols-3">
                  {[
                    { title: `Shared (${comparison.shared.length})`, items: comparison.shared },
                    { title: `Only ${detail.role.name} (${comparison.onlyA.length})`, items: comparison.onlyA },
                    { title: `Only ${compareDetail.role.name} (${comparison.onlyB.length})`, items: comparison.onlyB },
                  ].map((col) => (
                    <div key={col.title} className="rounded-lg border border-[var(--border)] p-3 space-y-2">
                      <div className="text-xs font-semibold">{col.title}</div>
                      {col.items.length === 0 ? (
                        <p className="text-xs text-[var(--foreground-muted)]">None</p>
                      ) : (
                        <ul className="space-y-1.5 text-xs">
                          {col.items.map((p) => (
                            <li
                              key={p.key}
                              className="flex items-center justify-between gap-2 rounded border border-[var(--border)]/60 px-2 py-1"
                            >
                              <code className="text-[11px]">{p.key}</code>
                              <div className="flex items-center gap-1">
                                {p.protected && <Lock className="h-3 w-3 text-amber-300" aria-label="Protected" />}
                                <span
                                  className={`rounded border px-1.5 py-0.5 text-[10px] capitalize ${
                                    RISK_BADGE_STYLES[p.risk_level] ?? RISK_BADGE_STYLES.low
                                  }`}
                                >
                                  {p.risk_level}
                                </span>
                              </div>
                            </li>
                          ))}
                        </ul>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        ) : (
          <div className="space-y-4">
            {/* Role Summary Banner */}
            <div className="rounded-lg border border-[var(--border)] bg-[var(--background)] p-4 space-y-3">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="text-base font-semibold">{detail.role.name}</h3>
                    <code className="rounded bg-[var(--surface-sunken)] px-2 py-0.5 text-xs">
                      {detail.role.key}
                    </code>
                    <span
                      className={`rounded px-2 py-0.5 text-xs font-medium ${
                        detail.role.assignable
                          ? "bg-emerald-500/15 text-emerald-300"
                          : "bg-amber-500/15 text-amber-300"
                      }`}
                    >
                      {detail.role.assignable ? "Assignable Staff Role" : "Reserved Role"}
                    </span>
                  </div>
                  <p className="mt-1 text-xs text-[var(--foreground-muted)]">{detail.role.description}</p>
                </div>
              </div>

              <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-5 text-xs">
                <div className="rounded border border-[var(--border)] p-2">
                  <div className="text-[var(--foreground-muted)]">Granted</div>
                  <div className="text-lg font-semibold text-emerald-300">
                    {detail.summary.effective_granted_permissions}
                  </div>
                </div>
                <div className="rounded border border-[var(--border)] p-2">
                  <div className="text-[var(--foreground-muted)]">Not Granted</div>
                  <div className="text-lg font-semibold">{detail.summary.ungranted_permissions}</div>
                </div>
                <div className="rounded border border-[var(--border)] p-2">
                  <div className="text-[var(--foreground-muted)]">Critical Risk</div>
                  <div className="text-lg font-semibold text-red-400">
                    {detail.summary.critical_risk_permission_count}
                  </div>
                </div>
                <div className="rounded border border-[var(--border)] p-2">
                  <div className="text-[var(--foreground-muted)]">High + Critical</div>
                  <div className="text-lg font-semibold text-amber-300">
                    {detail.summary.high_risk_permission_count}
                  </div>
                </div>
                <div className="rounded border border-[var(--border)] p-2">
                  <div className="text-[var(--foreground-muted)]">Protected</div>
                  <div className="text-lg font-semibold">{detail.summary.sensitive_permission_count}</div>
                </div>
              </div>

              {detail.summary.unclassified_permission_count > 0 && (
                <div className="flex items-center gap-2 rounded-lg border border-amber-500/40 bg-amber-500/10 p-2.5 text-xs text-amber-200">
                  <AlertTriangle className="h-4 w-4 shrink-0" />
                  <span>
                    {detail.summary.unclassified_permission_count} database permission(s) have no classification
                    metadata and are treated as protected by default.
                  </span>
                </div>
              )}
            </div>

            {/* Permission Explorer Filters */}
            <div className="flex flex-wrap items-center gap-2">
              <div className="relative min-w-[220px] flex-1">
                <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-[var(--foreground-muted)]" />
                <input
                  type="search"
                  aria-label="Search permissions"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Search permission key, description, or category…"
                  className="w-full rounded-lg border border-[var(--border)] bg-[var(--background)] py-1.5 pl-8 pr-3 text-xs"
                />
              </div>
              <select
                aria-label="Filter by category"
                value={categoryFilter}
                onChange={(e) => setCategoryFilter(e.target.value)}
                className="rounded-lg border border-[var(--border)] bg-[var(--background)] px-2.5 py-1.5 text-xs"
              >
                <option value="all">All categories</option>
                {categories.map((cat) => (
                  <option key={cat} value={cat}>
                    {cat}
                  </option>
                ))}
              </select>
              <select
                aria-label="Filter by risk level"
                value={riskFilter}
                onChange={(e) => setRiskFilter(e.target.value as RiskFilter)}
                className="rounded-lg border border-[var(--border)] bg-[var(--background)] px-2.5 py-1.5 text-xs"
              >
                <option value="all">All risk levels</option>
                <option value="critical">Critical</option>
                <option value="high">High</option>
                <option value="medium">Medium</option>
                <option value="low">Low</option>
              </select>
              <select
                aria-label="Filter by grant status"
                value={grantFilter}
                onChange={(e) => setGrantFilter(e.target.value as GrantFilter)}
                className="rounded-lg border border-[var(--border)] bg-[var(--background)] px-2.5 py-1.5 text-xs"
              >
                <option value="all">Granted &amp; not granted</option>
                <option value="granted">Granted only</option>
                <option value="ungranted">Not granted only</option>
              </select>
              <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-[var(--border)] bg-[var(--background)] px-2.5 py-1.5 text-xs">
                <input
                  type="checkbox"
                  checked={protectedOnly}
                  onChange={(e) => setProtectedOnly(e.target.checked)}
                />
                Protected only
              </label>
            </div>

            {/* Grouped Permission List */}
            {groupedPermissions.length === 0 ? (
              <div className="rounded-lg border border-[var(--border)] p-6 text-center text-xs text-[var(--foreground-muted)] space-y-2">
                <p>No permissions match the active filters.</p>
                <button
                  type="button"
                  onClick={() => {
                    setSearchQuery("");
                    setCategoryFilter("all");
                    setRiskFilter("all");
                    setGrantFilter("all");
                    setProtectedOnly(false);
                  }}
                  className="rounded border border-[var(--border)] px-3 py-1 hover:bg-[var(--surface-sunken)]"
                >
                  Clear filters
                </button>
              </div>
            ) : (
              <div className="space-y-3">
                {groupedPermissions.map(([category, items]) => {
                  const collapsed = Boolean(collapsedCategories[category]);
                  const grantedInCat = items.filter((i) => i.granted).length;
                  return (
                    <div key={category} className="rounded-lg border border-[var(--border)] overflow-hidden">
                      <button
                        type="button"
                        aria-expanded={!collapsed}
                        onClick={() =>
                          setCollapsedCategories((prev) => ({ ...prev, [category]: !collapsed }))
                        }
                        className="flex w-full items-center justify-between bg-[var(--surface-sunken)] px-3.5 py-2.5 text-left text-xs font-semibold"
                      >
                        <span className="flex items-center gap-2">
                          {collapsed ? (
                            <ChevronRight className="h-3.5 w-3.5" />
                          ) : (
                            <ChevronDown className="h-3.5 w-3.5" />
                          )}
                          {category}
                        </span>
                        <span className="text-[var(--foreground-muted)] font-normal">
                          {grantedInCat} / {items.length} granted
                        </span>
                      </button>
                      {!collapsed && (
                        <div className="divide-y divide-[var(--border)]/60">
                          {items.map((perm) => (
                            <div
                              key={perm.key}
                              className={`flex flex-wrap items-start justify-between gap-3 px-3.5 py-2.5 text-xs ${
                                perm.granted ? "" : "opacity-65"
                              }`}
                            >
                              <div className="space-y-1">
                                <div className="flex flex-wrap items-center gap-2">
                                  {perm.granted ? (
                                    <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" aria-label="Granted" />
                                  ) : (
                                    <XCircle
                                      className="h-3.5 w-3.5 text-[var(--foreground-muted)]"
                                      aria-label="Not granted"
                                    />
                                  )}
                                  <code className="font-semibold text-[var(--foreground)]">{perm.key}</code>
                                  <span
                                    className={`rounded border px-1.5 py-0.5 text-[10px] capitalize ${
                                      RISK_BADGE_STYLES[perm.risk_level] ?? RISK_BADGE_STYLES.low
                                    }`}
                                  >
                                    {perm.risk_level}
                                  </span>
                                  {perm.protected && (
                                    <span className="inline-flex items-center gap-1 rounded border border-amber-500/30 bg-amber-500/10 px-1.5 py-0.5 text-[10px] text-amber-300">
                                      <ShieldAlert className="h-3 w-3" />
                                      Protected
                                    </span>
                                  )}
                                  {!perm.classified && (
                                    <span className="rounded border border-red-500/40 bg-red-500/15 px-1.5 py-0.5 text-[10px] text-red-300">
                                      Unclassified
                                    </span>
                                  )}
                                </div>
                                <p className="text-[var(--foreground-muted)]">{perm.description}</p>
                                <div className="text-[11px] text-[var(--foreground-subtle)]">
                                  Action: {perm.intended_action}
                                  {perm.api_areas.length > 0 ? ` · APIs: ${perm.api_areas.join(", ")}` : ""}
                                </div>
                              </div>
                              <span
                                className={`rounded px-2 py-0.5 text-[11px] font-medium ${
                                  perm.granted
                                    ? "bg-emerald-500/15 text-emerald-300"
                                    : "bg-[var(--surface-sunken)] text-[var(--foreground-muted)]"
                                }`}
                              >
                                {perm.granted ? "Granted" : "Not granted"}
                              </span>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        )
      ) : null}
    </section>
  );
}
