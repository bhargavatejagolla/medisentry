"use client";

import { useCallback, useEffect, useState } from "react";
import { z } from "zod";
import { ShieldCheck, UserPlus, Users } from "lucide-react";
import { ApiError, apiRequest } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { ErrorPanel } from "@/components/feedback/error-panel";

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

type RoleItem = z.infer<typeof RoleItemSchema>;
type MemberItem = z.infer<typeof MemberItemSchema>;

export default function AdministrationPage() {
  const { activeOrganization, activeRoles, activePermissions, hasPermission } = useAuth();
  const [roles, setRoles] = useState<RoleItem[]>([]);
  const [members, setMembers] = useState<MemberItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<ApiError | null>(null);
  const [targetEmail, setTargetEmail] = useState("");
  const [selectedRole, setSelectedRole] = useState("clinician");
  const [actionMessage, setActionMessage] = useState<string | null>(null);

  const loadAdminData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [catalogue, orgMembers] = await Promise.all([
        apiRequest("/roles/catalogue", z.array(RoleItemSchema)),
        apiRequest("/roles/members", z.array(MemberItemSchema)),
      ]);
      setRoles(catalogue);
      setMembers(orgMembers);
    } catch (err) {
      setError(err instanceof ApiError ? err : new ApiError(500, "Failed to load organization administration data."));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadAdminData();
  }, [loadAdminData, activeOrganization?.id]);

  async function onboardMember(email: string, roleKey: string) {
    setActionMessage(null);
    try {
      await apiRequest("/roles/members", z.any(), {
        method: "POST",
        body: JSON.stringify({ email, role_key: roleKey }),
      });
      setActionMessage(`Added ${email} with role "${roleKey}".`);
      setTargetEmail("");
      await loadAdminData();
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
      await loadAdminData();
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
      await loadAdminData();
    } catch (err) {
      setActionMessage(err instanceof ApiError ? err.detail : "Failed to update membership status.");
    }
  }

  if (error) {
    return (
      <div className="mx-auto max-w-5xl p-6">
        <ErrorPanel error={error} onRetry={() => void loadAdminData()} backHref="/" backLabel="Back to overview" />
      </div>
    );
  }

  return (
    <main className="mx-auto max-w-6xl space-y-6 p-6">
      <div>
        <h1 className="text-2xl font-semibold">Organization Administration</h1>
        <p className="text-sm text-[var(--foreground-muted)]">
          Manage staff memberships, RBAC roles, and verified permissions for your active organization.
        </p>
      </div>

      {actionMessage && (
        <div className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-3 text-sm">
          {actionMessage}
        </div>
      )}

      <section className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5 space-y-3">
        <div className="flex items-center gap-2 text-sm font-semibold">
          <ShieldCheck className="h-4 w-4 text-[var(--primary)]" />
          Active Organization Context
        </div>
        {activeOrganization ? (
          <div className="grid gap-3 text-sm sm:grid-cols-3">
            <div>
              <div className="text-xs text-[var(--foreground-muted)]">Organization</div>
              <div className="font-medium">{activeOrganization.name}</div>
              <div className="text-xs text-[var(--foreground-subtle)]">{activeOrganization.slug}</div>
            </div>
            <div>
              <div className="text-xs text-[var(--foreground-muted)]">Your Assigned Roles</div>
              <div className="font-medium">{activeRoles.join(", ") || "None"}</div>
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

      {hasPermission("membership.role.assign") && (
        <section className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5 space-y-3">
          <div className="flex items-center gap-2 text-sm font-semibold">
            <UserPlus className="h-4 w-4 text-[var(--primary)]" />
            Assign Role to User
          </div>
          <div className="flex flex-wrap gap-2">
            <input
              type="email"
              value={targetEmail}
              onChange={(e) => setTargetEmail(e.target.value)}
              placeholder="Staff email (must have signed in once)"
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
        </section>
      )}

      <section className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5 space-y-3">
        <div className="flex items-center gap-2 text-sm font-semibold">
          <Users className="h-4 w-4 text-[var(--primary)]" />
          Organization Members ({members.length})
        </div>
        {loading ? (
          <p className="text-sm text-[var(--foreground-muted)]">Loading members…</p>
        ) : members.length === 0 ? (
          <p className="text-sm text-[var(--foreground-muted)]">No active members found.</p>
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
                {members.map((m) => (
                  <tr key={m.user_id} className="border-b border-[var(--border)]/50">
                    <td className="py-2.5 pr-4">
                      <div className="font-medium">{m.display_name || m.email}</div>
                      <div className="text-xs text-[var(--foreground-subtle)]">{m.email} · {m.user_id}</div>
                    </td>
                    <td className="py-2.5 pr-4">{m.status}</td>
                    <td className="py-2.5 pr-4">
                      <div className="flex flex-wrap gap-1.5">
                        {m.roles.map((r) => (
                          <span key={r} className="inline-flex items-center gap-1 rounded bg-[var(--surface-sunken)] px-2 py-0.5 text-xs">
                            {r}
                            {hasPermission("membership.role.assign") && (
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
                      {hasPermission("membership.role.assign") ? (
                        <button
                          type="button"
                          onClick={() => void toggleMemberStatus(m.user_id, m.status)}
                          className="rounded border border-[var(--border)] px-2.5 py-1 text-xs hover:bg-[var(--surface-sunken)]"
                        >
                          {m.status === "active" ? "Suspend" : "Reactivate"}
                        </button>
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
    </main>
  );
}
