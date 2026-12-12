import type { Session } from "@supabase/supabase-js";

const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export async function recordAuthEvent(
  session: Session,
  event: "login" | "logout",
  organizationId?: string | null,
): Promise<void> {
  try {
    // Ensure the application profile exists before the first audit event.
    await fetch(`${API_BASE}/auth/me`, {
      headers: { Authorization: `Bearer ${session.access_token}` },
      cache: "no-store",
    });
    await fetch(`${API_BASE}/auth/events`, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${session.access_token}`,
        "Content-Type": "application/json",
        ...(organizationId ? { "X-Organization-ID": organizationId } : {}),
      },
      body: JSON.stringify({ event }),
      cache: "no-store",
      keepalive: event === "logout",
    });
  } catch {
    // Auth must not be blocked by a temporarily unavailable audit endpoint.
    // The client never fabricates a successful audit acknowledgement.
  }
}
