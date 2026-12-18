"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { z } from "zod";
import {
  Activity,
  AlertTriangle,
  Building2,
  ClipboardCheck,
  RefreshCw,
  Search,
  UserCheck,
  UserPlus,
  Users,
} from "lucide-react";
import { ApiError, apiRequest } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { organizationApi } from "@/lib/organization-api";
import { ErrorPanel } from "@/components/feedback/error-panel";
import { PermissionInspector } from "@/components/settings/permission-inspector";

const RoleItemSchema = z.object({
  key: z.string(),
  name: z.string(),
  description: z.string(),
});

const MemberItemSchema = z.object({
  user_id: z.string(),
  email: z.string(),
  display_name: z.string(),
  status: z.string(),
  roles: z.array(z.string()),
});

const DirectoryUserSchema = z.object({
  user_id: z.string(),
  email: z.string(),
  display_name: z.string(),
  status: z.string(),
  roles: z.array(z.string()),
  linked_patient_ids: z.array(z.string()),
});

const AccessRequestItemSchema = z.object({
  id: z.string(),
  organization_id: z.string(),
  requester_user_id: z.string(),
  requester_email: z.string(),
  requester_name: z.string(),
  request_type: z.string(),
  status: z.string(),
  patient_display_name: z.string().nullable().optional(),
  patient_dob: z.string().nullable().optional(),
  note: z.string().nullable().optional(),
  review_note: z.string().nullable().optional(),
  created_at: z.string().nullable().optional(),
});

type RoleItem = z.infer<typeof RoleItemSchema>;
type MemberItem = z.infer<typeof MemberItemSchema>;
type DirectoryUser = z.infer<typeof DirectoryUserSchema>;
type AccessRequestItem = z.infer<typeof AccessRequestItemSchema>;
type MemberStatusFilter = "all" | "active" | "suspended";
type AccessRequestFilter = "all" | "pending" | "approved" | "rejected";

const PRIMARY_STAFF_ROLE_KEYS = new Set(["clinician", "pharmacist"]);

function formatCount(value: number | null | undefined): string {
  return typeof value === "number" ? String(value) : "—";
}

function formatTimestamp(value: string | null | undefined): string {
  if (!value) return "—";
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return value;
  return parsed.toLocaleString();
}

export default function AdministrationPage() {
  const queryClient = useQueryClient();
  const { user, activeOrganization, activeRoles, activePermissions, hasPermission } = useAuth();
  const [roles, setRoles] = useState<RoleItem[]>([]);
  const [members, setMembers] = useState<MemberItem[]>([]);
  const [directory, setDirectory] = useState<DirectoryUser[]>([]);
  const [accessRequests, setAccessRequests] = useState<AccessRequestItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<ApiError | null>(null);
  const [targetEmail, setTargetEmail] = useState("");
  const [selectedRole, setSelectedRole] = useState("clinician");
  const [actionMessage, setActionMessage] = useState<string | null>(null);
  const [memberStatusFilter, setMemberStatusFilter] = useState<MemberStatusFilter>("all");
  const [memberSearch, setMemberSearch] = useState("");
  const [requestFilter, setRequestFilter] = useState<AccessRequestFilter>("all");
  const [reviewNotes, setReviewNotes] = useState<Record<string, string>>({});
  const membersSectionRef = useRef<HTMLElement | null>(null);

  const canAssign = hasPermission("membership.role.assign");
  const canViewOverview =
    hasPermission("organization.manage") || hasPermission("membership.read");

  const overviewQueryKey = ["organization-overview", activeOrganization?.id ?? "none"] as const;

  const overviewQ = useQuery({
    queryKey: overviewQueryKey,
    queryFn: () => organizationApi.getOverview(),
    enabled: Boolean(activeOrganization?.id) && canViewOverview,
    refetchInterval: 60_000,
  });

  const invalidateOverview = useCallback(async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["organization-overview"] }),
      queryClient.invalidateQueries({ queryKey: ["role-catalogue-inspector"] }),
      queryClient.invalidateQueries({ queryKey: ["role-permissions-detail"] }),
    ]);
  }, [queryClient]);

  const loadAdminData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [catalogue, orgMembers] = await Promise.all([
        apiRequest("/roles/catalogue", z.array(RoleItemSchema)),
        apiRequest("/roles/members", z.array(MemberItemSchema)),
      ]);
      const filtered = catalogue.filter((r) => PRIMARY_STAFF_ROLE_KEYS.has(r.key));
      setRoles(filtered.length > 0 ? filtered : catalogue);
      setMembers(orgMembers);
      if (canAssign) {
        const [allLogins, reqs] = await Promise.all([
          apiRequest("/roles/directory", z.array(DirectoryUserSchema)),
          apiRequest("/roles/access-requests", z.array(AccessRequestItemSchema)),
        ]);
        setDirectory(allLogins);
        setAccessRequests(reqs);
      } else {
        setDirectory([]);
        setAccessRequests([]);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err : new ApiError(500, "Failed to load organization administration data."));
    } finally {
      setLoading(false);
    }
  }, [canAssign]);

  useEffect(() => {
    void Promise.resolve().then(() => loadAdminData());
  }, [loadAdminData, activeOrganization?.id]);

  async function handleRefreshAll() {
    await Promise.all([
      loadAdminData(),
      canViewOverview && activeOrganization?.id ? overviewQ.refetch() : Promise.resolve(),
    ]);
  }

  async function handleAccessRequest(requestId: string, decision: "approve" | "reject") {
    setActionMessage(null);
    const note = reviewNotes[requestId]?.trim();
    try {
      await apiRequest(`/roles/access-requests/${encodeURIComponent(requestId)}/${decision}`, z.any(), {
        method: "POST",
        body: JSON.stringify(note ? { review_note: note } : {}),
      });
      setReviewNotes((prev) => {
        const next = { ...prev };
        delete next[requestId];
        return next;
      });
      setActionMessage(`Request ${decision === "approve" ? "approved" : "declined"}.`);
      await Promise.all([loadAdminData(), invalidateOverview()]);
    } catch (err) {
      setActionMessage(err instanceof ApiError ? err.detail : `Failed to ${decision} request.`);
    }
  }

  async function onboardMember(email: string, roleKey: string) {
    setActionMessage(null);
    try {
      await apiRequest("/roles/members", z.any(), {
        method: "POST",
        body: JSON.stringify({ email, role_key: roleKey }),
      });
      setActionMessage(`Added ${email} with role "${roleKey}".`);
      setTargetEmail("");
      await Promise.all([loadAdminData(), invalidateOverview()]);
    } catch (err) {
      setActionMessage(err instanceof ApiError ? err.detail : "Failed to add member.");
    }
  }

  async function revokeRole(userId: string, roleKey: string) {
    setActionMessage(null);
    try {
      await apiRequest(`/roles/members/${encodeURIComponent(userId)}/${encodeURIComponent(roleKey)}`, z.any(), {
        method: "DELETE",
      });
      setActionMessage(`Revoked role "${roleKey}" from ${userId}.`);
      await Promise.all([loadAdminData(), invalidateOverview()]);
    } catch (err) {
      setActionMessage(err instanceof ApiError ? err.detail : "Failed to revoke role.");
    }
  }

  async function toggleMemberStatus(userId: string, currentStatus: string) {
    setActionMessage(null);
    const nextStatus = currentStatus === "active" ? "suspended" : "active";
    try {
      await apiRequest(`/roles/members/${encodeURIComponent(userId)}/status`, z.any(), {
        method: "PATCH",
        body: JSON.stringify({ status: nextStatus }),
      });
      setActionMessage(`Updated membership status for ${userId} to "${nextStatus}".`);
      await Promise.all([loadAdminData(), invalidateOverview()]);
    } catch (err) {
      setActionMessage(err instanceof ApiError ? err.detail : "Failed to update membership status.");
    }
  }

  function handleSelectMemberFilter(next: MemberStatusFilter) {
    setMemberStatusFilter((prev) => (prev === next ? "all" : next));
    membersSectionRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  const filteredMembers = useMemo(() => {
    const q = memberSearch.trim().toLowerCase();
    return members.filter((m) => {
      if (memberStatusFilter !== "all" && m.status !== memberStatusFilter) {
        return false;
      }
      if (!q) return true;
      return (
        m.display_name.toLowerCase().includes(q) ||
        m.email.toLowerCase().includes(q) ||
        m.roles.some((r) => r.toLowerCase().includes(q))
      );
    });
  }, [members, memberStatusFilter, memberSearch]);

  const filteredRequests = useMemo(() => {
    if (requestFilter === "all") return accessRequests;
    return accessRequests.filter((r) => r.status === requestFilter);
  }, [accessRequests, requestFilter]);

  if (error) {
    return (
      <div className="mx-auto max-w-5xl p-6">
        <ErrorPanel error={error} onRetry={() => void loadAdminData()} backHref="/" backLabel="Back to overview" />
      </div>
    );
  }

  const overview = overviewQ.data;
  const overviewError =
    overviewQ.error instanceof ApiError
      ? overviewQ.error
      : overviewQ.error
        ? new ApiError(500, "Failed to load organization overview.")
        : null;

  return (
    <main className="mx-auto max-w-6xl space-y-6 p-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold">Organization Administration</h1>
          <p className="text-sm text-[var(--foreground-muted)]">
            Live organization overview, staff memberships, RBAC roles, and verified permissions.
          </p>
        </div>
        <div className="flex items-center gap-3">
          {overview?.generated_at && (
            <span className="text-xs text-[var(--foreground-muted)]">
              Updated {formatTimestamp(overview.generated_at)}
            </span>
          )}
          <button
            type="button"
            onClick={() => void handleRefreshAll()}
            disabled={loading || overviewQ.isFetching}
            className="inline-flex items-center gap-2 rounded-lg border border-[var(--border)] bg-[var(--surface)] px-3 py-2 text-xs font-medium hover:bg-[var(--surface-sunken)] disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${overviewQ.isFetching ? "animate-spin" : ""}`} />
            Refresh
          </button>
        </div>
      </div>

      {actionMessage && (
        <div className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-3 text-sm">
          {actionMessage}
        </div>
      )}

      {/* Organization Header & Context */}
      <section className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2 text-sm font-semibold">
            <Building2 className="h-4 w-4 text-[var(--primary)]" />
            Organization Overview &amp; Active Context
          </div>
          {overview?.organization.status && (
            <span className="rounded-full bg-[var(--primary)]/15 px-2.5 py-0.5 text-xs font-medium capitalize text-[var(--primary)]">
              {overview.organization.status}
            </span>
          )}
        </div>
        {activeOrganization ? (
          <div className="grid gap-4 text-sm sm:grid-cols-3">
            <div>
              <div className="text-xs text-[var(--foreground-muted)]">Organization</div>
              <div className="font-medium">{overview?.organization.name ?? activeOrganization.name}</div>
              <div className="text-xs text-[var(--foreground-subtle)]">
                {overview?.organization.slug ?? activeOrganization.slug}
              </div>
            </div>
            <div>
              <div className="text-xs text-[var(--foreground-muted)]">Your Assigned Roles</div>
              <div className="font-medium">
                {(overview?.organization.effective_roles ?? activeRoles).join(", ") || "None"}
              </div>
            </div>
            <div>
              <div className="text-xs text-[var(--foreground-muted)]">Effective Permissions</div>
              <div className="text-xs text-[var(--foreground-muted)]">
                {activePermissions.length} permissions granted
              </div>
            </div>
          </div>
        ) : (
          <p className="text-sm text-[var(--foreground-muted)]">No active organization selected.</p>
        )}
      </section>

      {/* Phase 4.1 Overview Metrics & Timeline */}
      {canViewOverview && activeOrganization && (
        <section aria-label="Organization Overview Metrics" className="space-y-4">
          {overviewQ.isLoading ? (
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              {Array.from({ length: 4 }).map((_, idx) => (
                <div
                  key={idx}
                  className="h-24 animate-pulse rounded-xl border border-[var(--border)] bg-[var(--surface)]"
                />
              ))}
            </div>
          ) : overviewError ? (
            <ErrorPanel error={overviewError} onRetry={() => void overviewQ.refetch()} />
          ) : overview ? (
            <>
              <div className="grid gap-4 lg:grid-cols-3">
                {/* Membership Overview Cards (clickable filters) */}
                <div className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-4 space-y-3">
                  <div className="flex items-center justify-between">
                    <span className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-[var(--foreground-muted)]">
                      <Users className="h-3.5 w-3.5 text-[var(--primary)]" />
                      Memberships
                    </span>
                    <span className="text-xs text-[var(--foreground-muted)]">
                      Total {overview.memberships.total}
                    </span>
                  </div>
                  <div className="grid grid-cols-2 gap-2">
                    <button
                      type="button"
                      aria-pressed={memberStatusFilter === "active"}
                      onClick={() => handleSelectMemberFilter("active")}
                      className={`rounded-lg border p-2.5 text-left transition ${
                        memberStatusFilter === "active"
                          ? "border-[var(--primary)] bg-[var(--primary)]/10"
                          : "border-[var(--border)] hover:bg-[var(--surface-sunken)]"
                      }`}
                    >
                      <div className="text-xs text-[var(--foreground-muted)]">Active</div>
                      <div className="text-xl font-semibold">{overview.memberships.active}</div>
                    </button>
                    <button
                      type="button"
                      aria-pressed={memberStatusFilter === "suspended"}
                      onClick={() => handleSelectMemberFilter("suspended")}
                      className={`rounded-lg border p-2.5 text-left transition ${
                        memberStatusFilter === "suspended"
                          ? "border-amber-500 bg-amber-500/10"
                          : "border-[var(--border)] hover:bg-[var(--surface-sunken)]"
                      }`}
                    >
                      <div className="text-xs text-[var(--foreground-muted)]">Suspended</div>
                      <div className="text-xl font-semibold">{overview.memberships.suspended}</div>
                    </button>
                  </div>
                </div>

                {/* Access Request Overview */}
                <div className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-4 space-y-3">
                  <div className="flex items-center justify-between">
                    <span className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-[var(--foreground-muted)]">
                      <UserCheck className="h-3.5 w-3.5 text-[var(--primary)]" />
                      Access Requests
                    </span>
                    <span className="text-xs text-[var(--foreground-muted)]">Onboarding queue</span>
                  </div>
                  <div className="grid grid-cols-3 gap-2">
                    <div className="rounded-lg border border-[var(--border)] p-2.5">
                      <div className="text-xs text-[var(--foreground-muted)]">Pending</div>
                      <div className="text-xl font-semibold">{overview.access_requests.pending}</div>
                    </div>
                    <div className="rounded-lg border border-[var(--border)] p-2.5">
                      <div className="text-xs text-[var(--foreground-muted)]">Approved</div>
                      <div className="text-xl font-semibold">{overview.access_requests.approved}</div>
                    </div>
                    <div className="rounded-lg border border-[var(--border)] p-2.5">
                      <div className="text-xs text-[var(--foreground-muted)]">Declined</div>
                      <div className="text-xl font-semibold">{overview.access_requests.rejected}</div>
                    </div>
                  </div>
                </div>

                {/* Operational & Safety Workload Summary */}
                <div className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-4 space-y-3">
                  <div className="flex items-center justify-between">
                    <span className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-[var(--foreground-muted)]">
                      <AlertTriangle className="h-3.5 w-3.5 text-[var(--primary)]" />
                      Operational Workload
                    </span>
                    <span className="text-xs text-[var(--foreground-muted)]">
                      {overview.reporting_window_hours}h window
                    </span>
                  </div>
                  <div className="grid grid-cols-2 gap-2 text-xs">
                    <div className="rounded-lg border border-[var(--border)] p-2">
                      <div className="text-[var(--foreground-muted)]">Active Escalations</div>
                      <div className="text-base font-semibold">
                        {formatCount(overview.operations.active_escalations)}
                        {typeof overview.operations.unassigned_escalations === "number" && (
                          <span className="ml-1.5 text-xs font-normal text-[var(--foreground-muted)]">
                            ({overview.operations.unassigned_escalations} unassigned)
                          </span>
                        )}
                      </div>
                    </div>
                    <div className="rounded-lg border border-[var(--border)] p-2">
                      <div className="text-[var(--foreground-muted)]">Open Safety Findings</div>
                      <div className="text-base font-semibold">
                        {formatCount(overview.operations.open_safety_findings)}
                        {typeof overview.operations.high_severity_findings === "number" && (
                          <span className="ml-1.5 text-xs font-normal text-[var(--foreground-muted)]">
                            ({overview.operations.high_severity_findings} high)
                          </span>
                        )}
                      </div>
                    </div>
                    <div className="rounded-lg border border-[var(--border)] p-2">
                      <div className="text-[var(--foreground-muted)]">Pending Reconciliations</div>
                      <div className="text-base font-semibold">
                        {formatCount(overview.operations.pending_reconciliations)}
                      </div>
                    </div>
                    <div className="rounded-lg border border-[var(--border)] p-2">
                      <div className="text-[var(--foreground-muted)]">Audit Events (24h)</div>
                      <div className="text-base font-semibold">
                        {formatCount(overview.operations.recent_audit_events_24h)}
                      </div>
                    </div>
                  </div>
                </div>
              </div>

              {/* Recent Organizational Activity Timeline (non-PHI) */}
              <div className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5 space-y-3">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2 text-sm font-semibold">
                    <Activity className="h-4 w-4 text-[var(--primary)]" />
                    Recent Organizational Activity
                  </div>
                  <span className="text-xs text-[var(--foreground-muted)]">Non-PHI audit log</span>
                </div>
                {overview.recent_activity === null ? (
                  <p className="text-xs text-[var(--foreground-muted)]">
                    Audit activity is hidden because your role does not include <code>audit.read</code>.
                  </p>
                ) : overview.recent_activity.length === 0 ? (
                  <p className="text-xs text-[var(--foreground-muted)]">
                    No audit events recorded for this organization yet.
                  </p>
                ) : (
                  <div className="divide-y divide-[var(--border)]/60">
                    {overview.recent_activity.map((item) => (
                      <div key={item.id} className="flex flex-wrap items-center justify-between gap-2 py-2.5 text-xs">
                        <div className="space-y-0.5">
                          <div className="font-medium text-sm">
                            {item.action.replaceAll("_", " ")}
                            <span className="ml-2 text-xs font-normal text-[var(--foreground-muted)]">
                              on {item.target_type}
                            </span>
                          </div>
                          <div className="text-[var(--foreground-muted)]">
                            Actor: {item.actor_name || item.actor_id || "System"}
                            {item.target_id ? ` · Target ${item.target_id.slice(0, 8)}…` : ""}
                          </div>
                        </div>
                        <div className="flex items-center gap-2">
                          <span className="rounded bg-[var(--surface-sunken)] px-2 py-0.5 capitalize">
                            {item.outcome}
                          </span>
                          <span className="text-[var(--foreground-muted)]">
                            {formatTimestamp(item.occurred_at)}
                          </span>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </>
          ) : null}
        </section>
      )}

      {canAssign && accessRequests.length > 0 && (
        <section className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-sm font-semibold">
              <ClipboardCheck className="h-4 w-4 text-[var(--primary)]" />
              Access &amp; Patient-Linking Requests ({accessRequests.filter((r) => r.status === "pending").length} pending)
            </div>
            <div className="flex flex-wrap gap-1.5 text-xs">
              {(["all", "pending", "approved", "rejected"] as const).map((tab) => (
                <button
                  key={tab}
                  type="button"
                  onClick={() => setRequestFilter(tab)}
                  className={`rounded-lg border px-2.5 py-1 capitalize ${
                    requestFilter === tab
                      ? "border-[var(--primary)] bg-[var(--primary)]/10 font-medium text-[var(--primary)]"
                      : "border-[var(--border)] hover:bg-[var(--surface-sunken)]"
                  }`}
                >
                  {tab === "rejected" ? "Declined" : tab}
                </button>
              ))}
            </div>
          </div>
          {filteredRequests.length === 0 ? (
            <p className="text-xs text-[var(--foreground-muted)]">
              No {requestFilter === "rejected" ? "declined" : requestFilter} access requests.
            </p>
          ) : (
            <div className="space-y-2">
              {filteredRequests.map((req) => (
                <div key={req.id} className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-[var(--border)] p-3 text-xs">
                  <div className="space-y-0.5">
                    <div className="text-sm font-medium">
                      {req.requester_name || req.requester_email} · <span className="text-[var(--primary)]">{req.request_type.replace("_", " ")}</span>
                    </div>
                    <div className="text-[var(--foreground-muted)]">
                      {req.requester_email}
                      {req.patient_display_name ? ` · Patient: ${req.patient_display_name}` : ""}
                      {req.note ? ` · "${req.note}"` : ""}
                    </div>
                    {req.review_note && (
                      <div className="text-[var(--foreground-subtle)]">
                        Review note: {req.review_note}
                      </div>
                    )}
                  </div>
                  {req.status === "pending" ? (
                    <div className="flex flex-wrap items-center gap-2">
                      <input
                        type="text"
                        value={reviewNotes[req.id] ?? ""}
                        onChange={(e) =>
                          setReviewNotes((prev) => ({ ...prev, [req.id]: e.target.value }))
                        }
                        placeholder="Optional review note"
                        className="w-44 rounded-lg border border-[var(--border)] bg-[var(--background)] px-2.5 py-1 text-xs"
                      />
                      <button
                        type="button"
                        onClick={() => void handleAccessRequest(req.id, "approve")}
                        className="rounded-lg bg-[var(--primary)] px-3 py-1.5 font-medium text-white"
                      >
                        Approve
                      </button>
                      <button
                        type="button"
                        onClick={() => void handleAccessRequest(req.id, "reject")}
                        className="rounded-lg border border-[var(--border)] px-3 py-1.5 font-medium hover:bg-[var(--surface-sunken)]"
                      >
                        Decline
                      </button>
                    </div>
                  ) : (
                    <span className="rounded bg-[var(--surface-sunken)] px-2.5 py-1 capitalize">{req.status}</span>
                  )}
                </div>
              ))}
            </div>
          )}
        </section>
      )}

      {canAssign && (
        <section className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5 space-y-4">
          <div>
            <div className="flex items-center gap-2 text-sm font-semibold">
              <UserPlus className="h-4 w-4 text-[var(--primary)]" />
              Assign Role to Registered Login (3 Primary Roles Only)
            </div>
            <p className="mt-1 text-xs text-[var(--foreground-muted)]">
              Staff roles are focused on <strong>Clinician</strong> and <strong>Pharmacist</strong>. Link <strong>Patient</strong> logins directly to their Patient 360° record.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <input
              type="email"
              value={targetEmail}
              onChange={(e) => setTargetEmail(e.target.value)}
              placeholder="Staff email (or click Assign in the directory below)"
              className="min-w-[280px] flex-1 rounded-lg border border-[var(--border)] bg-[var(--background)] px-3 py-2 text-sm"
            />
            <select
              value={selectedRole}
              onChange={(e) => setSelectedRole(e.target.value)}
              className="rounded-lg border border-[var(--border)] bg-[var(--background)] px-3 py-2 text-sm"
            >
              {roles.map((r) => (
                <option key={r.key} value={r.key}>
                  {r.name} ({r.key})
                </option>
              ))}
            </select>
            <button
              type="button"
              disabled={!targetEmail.trim()}
              onClick={() => void onboardMember(targetEmail.trim(), selectedRole)}
              className="rounded-lg bg-[var(--primary)] px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
            >
              Add / Assign Role
            </button>
          </div>

          <div className="border-t border-[var(--border)] pt-3">
            <div className="mb-2 text-xs font-semibold uppercase tracking-wide text-[var(--foreground-muted)]">
              All Registered Logins ({directory.length})
            </div>
            {directory.length === 0 ? (
              <p className="text-xs text-[var(--foreground-muted)]">No registered user accounts found yet.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-[var(--border)] text-[var(--foreground-muted)]">
                      <th className="py-2 pr-3">Account</th>
                      <th className="py-2 pr-3">Current Roles / Links</th>
                      <th className="py-2">Quick Assign</th>
                    </tr>
                  </thead>
                  <tbody>
                    {directory.map((u) => (
                      <tr key={u.user_id} className="border-b border-[var(--border)]/50">
                        <td className="py-2 pr-3">
                          <div className="font-medium text-sm">{u.display_name || u.email}</div>
                          <div className="text-[var(--foreground-subtle)]">{u.email}</div>
                        </td>
                        <td className="py-2 pr-3">
                          <div className="flex flex-wrap gap-1">
                            {u.roles.length > 0 ? (
                              u.roles.map((r) => (
                                <span key={r} className="rounded bg-[var(--surface-sunken)] px-2 py-0.5 font-medium">
                                  {r}
                                </span>
                              ))
                            ) : u.linked_patient_ids.length > 0 ? (
                              <span className="rounded bg-[var(--primary)]/15 px-2 py-0.5 text-[var(--primary)] font-medium">
                                Patient ({u.linked_patient_ids.length} linked)
                              </span>
                            ) : (
                              <span className="text-[var(--foreground-muted)]">Unassigned login</span>
                            )}
                          </div>
                        </td>
                        <td className="py-2">
                          <div className="flex flex-wrap gap-1.5">
                            <button
                              type="button"
                              onClick={() => void onboardMember(u.email, "clinician")}
                              className="rounded border border-[var(--border)] px-2.5 py-1 hover:bg-[var(--surface-sunken)]"
                            >
                              + Clinician
                            </button>
                            <button
                              type="button"
                              onClick={() => void onboardMember(u.email, "pharmacist")}
                              className="rounded border border-[var(--border)] px-2.5 py-1 hover:bg-[var(--surface-sunken)]"
                            >
                              + Pharmacist
                            </button>
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </section>
      )}

      <section ref={membersSectionRef} className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2 text-sm font-semibold">
            <Users className="h-4 w-4 text-[var(--primary)]" />
            Organization Members ({filteredMembers.length}
            {memberStatusFilter !== "all" || memberSearch.trim() ? ` of ${members.length}` : ""})
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <div className="relative">
              <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-[var(--foreground-muted)]" />
              <input
                type="search"
                value={memberSearch}
                onChange={(e) => setMemberSearch(e.target.value)}
                placeholder="Search name, email, role…"
                className="w-52 rounded-lg border border-[var(--border)] bg-[var(--background)] py-1.5 pl-8 pr-2.5 text-xs"
              />
            </div>
            {memberStatusFilter !== "all" && (
              <button
                type="button"
                onClick={() => setMemberStatusFilter("all")}
                className="rounded-lg border border-[var(--border)] px-2.5 py-1 text-xs hover:bg-[var(--surface-sunken)]"
              >
                Clear filter ({memberStatusFilter})
              </button>
            )}
          </div>
        </div>
        {loading ? (
          <p className="text-sm text-[var(--foreground-muted)]">Loading members…</p>
        ) : filteredMembers.length === 0 ? (
          <p className="text-sm text-[var(--foreground-muted)]">
            {memberStatusFilter === "all"
              ? "No active members found."
              : `No ${memberStatusFilter} members found.`}
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-[var(--border)] text-xs text-[var(--foreground-muted)]">
                  <th className="py-2 pr-4">Member</th>
                  <th className="py-2 pr-4">Status</th>
                  <th className="py-2 pr-4">Assigned Roles</th>
                  <th className="py-2">Actions</th>
                </tr>
              </thead>
              <tbody>
                {filteredMembers.map((m) => (
                  <tr key={m.user_id} className="border-b border-[var(--border)]/50">
                    <td className="py-2.5 pr-4">
                      <div className="font-medium">{m.display_name || m.email}</div>
                      <div className="text-xs text-[var(--foreground-subtle)]">{m.email} · {m.user_id}</div>
                    </td>
                    <td className="py-2.5 pr-4 capitalize">{m.status}</td>
                    <td className="py-2.5 pr-4">
                      <div className="flex flex-wrap gap-1.5">
                        {m.roles.map((r) => (
                          <span key={r} className="inline-flex items-center gap-1 rounded bg-[var(--surface-sunken)] px-2 py-0.5 text-xs">
                            {r}
                            {canAssign && (
                              <button
                                type="button"
                                onClick={() => void revokeRole(m.user_id, r)}
                                className="ml-1 text-red-500 hover:underline"
                                title={`Revoke ${r}`}
                              >
                                ×
                              </button>
                            )}
                          </span>
                        ))}
                      </div>
                    </td>
                    <td className="py-2.5 text-xs text-[var(--foreground-muted)]">
                      {canAssign ? (
                        m.user_id === user?.id ? (
                          <span className="text-[var(--foreground-subtle)]">Current session</span>
                        ) : (
                          <button
                            type="button"
                            onClick={() => void toggleMemberStatus(m.user_id, m.status)}
                            className="rounded border border-[var(--border)] px-2.5 py-1 text-xs hover:bg-[var(--surface-sunken)]"
                          >
                            {m.status === "active" ? "Suspend" : "Reactivate"}
                          </button>
                        )
                      ) : (
                        "Read-only"
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <PermissionInspector
        organizationId={activeOrganization?.id}
        canInspect={hasPermission("membership.read")}
      />
    </main>
  );
}
