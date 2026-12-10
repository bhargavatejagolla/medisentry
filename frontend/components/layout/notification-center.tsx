"use client";

import { useEffect, useState } from "react";
import { Bell, Check, CheckCheck, Circle, Inbox, Trash2 } from "lucide-react";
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

export interface LocalNotification {
  id: string;
  title: string;
  body: string;
  read: boolean;
  createdAt: string;
  kind: "prototype";
}

const STORAGE_KEY = "medisentry:notifications:v1";

const INITIAL_NOTIFICATIONS: LocalNotification[] = [
  {
    id: "welcome-prototype-1",
    title: "MediSentry Workspace Ready (Prototype)",
    body: "This is a local system notice — not a clinical alert. Real-time backend alert notifications connect in Phase 2.",
    read: false,
    createdAt: "System notice",
    kind: "prototype",
  },
];

export function NotificationCenter() {
  const [open, setOpen] = useState(false);
  const [items, setItems] = useState<LocalNotification[]>(INITIAL_NOTIFICATIONS);
  const [hydrated, setHydrated] = useState(false);

  useEffect(() => {
    try {
      const raw = window.localStorage.getItem(STORAGE_KEY);
      if (raw) {
        const parsed = JSON.parse(raw) as LocalNotification[];
        if (Array.isArray(parsed)) setItems(parsed);
      }
    } catch {
      // ignore storage errors
    } finally {
      setHydrated(true);
    }
  }, []);

  useEffect(() => {
    if (!hydrated) return;
    try {
      window.localStorage.setItem(STORAGE_KEY, JSON.stringify(items));
    } catch {
      // ignore storage errors
    }
  }, [items, hydrated]);

  const unreadCount = items.filter((n) => !n.read).length;

  const toggleRead = (id: string) => {
    setItems((prev) =>
      prev.map((n) => (n.id === id ? { ...n, read: !n.read } : n))
    );
  };

  const markAllRead = () => {
    setItems((prev) => prev.map((n) => ({ ...n, read: true })));
  };

  const clearAll = () => {
    setItems([]);
  };

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button
          variant="ghost"
          size="icon"
          aria-label={`Notifications (${unreadCount} unread)`}
          className="relative h-8 w-8"
        >
          <Bell className="h-4 w-4" />
          {unreadCount > 0 && (
            <span
              aria-hidden="true"
              className="type-data absolute -right-0.5 -top-0.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-[var(--primary)] px-1 text-[10px] font-bold text-[var(--primary-foreground)]"
            >
              {unreadCount}
            </span>
          )}
        </Button>
      </DialogTrigger>

      <DialogContent className="max-w-md">
        <DialogHeader>
          <div className="flex items-center gap-2">
            <DialogTitle>Notification Centre</DialogTitle>
            <Badge variant="neutral">Local state</Badge>
          </div>
          <DialogDescription>
            Local prototype notices only. Backend clinical notification feeds
            will connect in Phase 2.
          </DialogDescription>
        </DialogHeader>

        <div className="max-h-72 space-y-2 overflow-y-auto py-1">
          {items.length === 0 ? (
            <div className="flex flex-col items-center gap-2 rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-sunken)] p-6 text-center">
              <Inbox className="h-6 w-6 text-[var(--foreground-subtle)]" />
              <div className="text-sm font-medium text-[var(--foreground)]">
                No notifications
              </div>
              <div className="type-small text-[var(--foreground-muted)]">
                You are all caught up.
              </div>
            </div>
          ) : (
            items.map((n) => (
              <div
                key={n.id}
                className={cn(
                  "rounded-[var(--radius-md)] border p-3 transition-colors",
                  n.read
                    ? "border-[var(--border)] bg-[var(--surface-sunken)] opacity-75"
                    : "border-[var(--glass-border)] bg-[var(--surface-raised)]"
                )}
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <Badge variant="info">Prototype</Badge>
                    <span className="text-[11px] text-[var(--foreground-subtle)]">
                      {n.createdAt}
                    </span>
                  </div>
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => toggleRead(n.id)}
                    aria-label={n.read ? "Mark as unread" : "Mark as read"}
                    className="h-6 px-2 text-[11px]"
                  >
                    {n.read ? (
                      <>
                        <Circle className="h-3 w-3" /> Unread
                      </>
                    ) : (
                      <>
                        <Check className="h-3 w-3" /> Mark read
                      </>
                    )}
                  </Button>
                </div>
                <div className="mt-1.5 text-sm font-medium text-[var(--foreground)]">
                  {n.title}
                </div>
                <div className="type-small mt-0.5 text-[var(--foreground-muted)]">
                  {n.body}
                </div>
              </div>
            ))
          )}
        </div>

        <DialogFooter className="justify-between sm:justify-between">
          <Button
            variant="ghost"
            size="sm"
            onClick={clearAll}
            disabled={items.length === 0}
          >
            <Trash2 className="h-3.5 w-3.5" />
            Clear all
          </Button>
          <Button
            variant="secondary"
            size="sm"
            onClick={markAllRead}
            disabled={unreadCount === 0}
          >
            <CheckCheck className="h-3.5 w-3.5" />
            Mark all read
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
