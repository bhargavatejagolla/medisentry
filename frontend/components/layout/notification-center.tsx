"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { z } from "zod";
import { Bell, Check, CheckCheck, Circle, Inbox } from "lucide-react";
import { apiRequest } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import {
  Badge,
  Button,
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui";
import { cn } from "@/lib/utils";

const NotificationSchema = z.object({
  id: z.string(),
  organization_id: z.string(),
  event_type: z.string(),
  title: z.string(),
  body: z.string(),
  resource_type: z.string().nullable().optional(),
  resource_id: z.string().nullable().optional(),
  read: z.boolean(),
  created_at: z.string().nullable().optional(),
});

type OperationalNotification = z.infer<typeof NotificationSchema>;

export function NotificationCenter() {
  const { user, hasPermission } = useAuth();
  const [open, setOpen] = useState(false);
  const [items, setItems] = useState<OperationalNotification[]>([]);

  const loadNotifications = useCallback(async () => {
    if (!user) return;
    try {
      const list = await apiRequest("/roles/notifications", z.array(NotificationSchema));
      setItems(list);
    } catch {
      // Keep quiet if user has no notification access yet
    }
  }, [user]);

  useEffect(() => {
    void Promise.resolve().then(() => loadNotifications());
  }, [loadNotifications]);

  const unreadCount = items.filter((n) => !n.read).length;

  async function markRead(id: string) {
    setItems((prev) => prev.map((n) => (n.id === id ? { ...n, read: true } : n)));
    try {
      await apiRequest(`/roles/notifications/${encodeURIComponent(id)}/read`, z.any(), { method: "PATCH" });
    } catch {
      // ignore transient error
    }
  }

  async function markAllRead() {
    setItems((prev) => prev.map((n) => ({ ...n, read: true })));
    try {
      await apiRequest("/roles/notifications/read-all", z.any(), { method: "POST" });
    } catch {
      // ignore transient error
    }
  }

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        setOpen(next);
        if (next) void loadNotifications();
      }}
    >
      <DialogTrigger asChild>
        <Button
          variant="ghost"
          size="icon"
          aria-label={
            unreadCount > 0
              ? `Notifications (${unreadCount} unread)`
              : "Notifications"
          }
          className="relative h-8 w-8 text-[var(--foreground-muted)] hover:text-[var(--foreground)]"
        >
          <Bell className="h-4 w-4" />
          {unreadCount > 0 && (
            <span
              aria-hidden="true"
              className="absolute right-1.5 top-1.5 h-2 w-2 rounded-full bg-[var(--primary)] ring-2 ring-[var(--surface)]"
            />
          )}
        </Button>
      </DialogTrigger>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <div className="flex items-center gap-2">
            <DialogTitle>Notifications</DialogTitle>
            <Badge variant="info">Live</Badge>
          </div>
          <DialogDescription>
            Persisted organization access requests, role approvals, and operational events.
          </DialogDescription>
        </DialogHeader>

        <div className="max-h-72 space-y-2 overflow-y-auto py-1">
          {items.length === 0 ? (
            <div className="flex flex-col items-center justify-center rounded-[var(--radius-md)] border border-dashed border-[var(--border)] px-4 py-8 text-center">
              <Inbox className="mb-2 h-6 w-6 text-[var(--foreground-subtle)]" />
              <p className="text-sm font-medium text-[var(--foreground)]">
                No notifications
              </p>
              <p className="mt-1 text-xs text-[var(--foreground-muted)]">
                New access requests and approvals will appear here.
              </p>
            </div>
          ) : (
            items.map((item) => (
              <div
                key={item.id}
                className={cn(
                  "rounded-[var(--radius-md)] border p-3 transition-colors",
                  item.read
                    ? "border-[var(--border)] bg-[var(--surface-sunken)]/50"
                    : "border-[var(--border-strong)] bg-[var(--surface-raised)]"
                )}
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-center gap-2">
                    {!item.read && (
                      <Circle className="h-2 w-2 shrink-0 fill-[var(--primary)] text-[var(--primary)]" />
                    )}
                    <span className="text-xs font-semibold text-[var(--foreground)]">
                      {item.title}
                    </span>
                  </div>
                  {item.created_at && (
                    <span className="text-[11px] text-[var(--foreground-subtle)]">
                      {item.created_at.slice(0, 10)}
                    </span>
                  )}
                </div>
                <p className="mt-1 text-xs leading-relaxed text-[var(--foreground-muted)]">
                  {item.body}
                </p>
                <div className="mt-2 flex items-center justify-between gap-2">
                  {hasPermission("membership.role.assign") && item.resource_type === "organization_access_request" ? (
                    <Link
                      href="/settings"
                      onClick={() => setOpen(false)}
                      className="text-[11px] font-medium text-[var(--primary)] hover:underline"
                    >
                      Review in Administration →
                    </Link>
                  ) : <span />}
                  {!item.read && (
                    <button
                      type="button"
                      onClick={() => void markRead(item.id)}
                      className="inline-flex items-center gap-1 text-[11px] font-medium text-[var(--link)] hover:underline"
                    >
                      <Check className="h-3 w-3" />
                      Mark read
                    </button>
                  )}
                </div>
              </div>
            ))
          )}
        </div>

        <DialogFooter className="gap-2 sm:justify-between">
          <Button
            type="button"
            variant="ghost"
            size="sm"
            disabled={unreadCount === 0}
            onClick={() => void markAllRead()}
          >
            <CheckCheck className="h-3.5 w-3.5" />
            Mark all read
          </Button>
          <Button type="button" size="sm" onClick={() => setOpen(false)}>
            Done
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
