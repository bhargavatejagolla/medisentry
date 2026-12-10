"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { AnimatePresence, motion } from "framer-motion";
import {
  ChevronRight,
  Menu,
  PanelLeftClose,
  PanelLeftOpen,
  ShieldCheck,
  X,
} from "lucide-react";
import {
  getRouteMeta,
  isNavActive,
  WORKSPACE_NAV,
} from "@/lib/navigation";
import { cn } from "@/lib/utils";
import { Badge, Button, Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui";

const STORAGE_KEY = "medisentry:sidebar-collapsed";

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname() ?? "/";
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);

  // Hydrate collapsed preference from localStorage
  useEffect(() => {
    try {
      const saved = window.localStorage.getItem(STORAGE_KEY);
      if (saved === "true") setCollapsed(true);
    } catch {
      // ignore storage errors
    }
  }, []);

  const toggleCollapsed = () => {
    setCollapsed((prev) => {
      const next = !prev;
      try {
        window.localStorage.setItem(STORAGE_KEY, String(next));
      } catch {
        // ignore storage errors
      }
      return next;
    });
  };

  // Close mobile drawer on route change or Escape
  useEffect(() => {
    setMobileOpen(false);
  }, [pathname]);

  useEffect(() => {
    if (!mobileOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setMobileOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [mobileOpen]);

  const meta = getRouteMeta(pathname);

  return (
    <TooltipProvider delayDuration={200}>
      <div className="flex min-h-screen bg-[var(--background)] text-[var(--foreground)]">
        {/* Desktop Sidebar */}
        <aside
          aria-label="Primary clinical navigation"
          className={cn(
            "hidden lg:flex lg:flex-col lg:shrink-0 border-r border-[var(--border)] bg-[var(--surface)] transition-[width] duration-[var(--duration-normal)] ease-[var(--ease-standard)]",
            collapsed ? "lg:w-[72px]" : "lg:w-64"
          )}
        >
          <SidebarContent
            pathname={pathname}
            collapsed={collapsed}
            onToggleCollapse={toggleCollapsed}
          />
        </aside>

        {/* Mobile Off-Canvas Sidebar */}
        <AnimatePresence>
          {mobileOpen && (
            <>
              <motion.div
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                exit={{ opacity: 0 }}
                transition={{ duration: 0.15 }}
                onClick={() => setMobileOpen(false)}
                className="fixed inset-0 z-40 bg-black/60 backdrop-blur-xs lg:hidden"
                aria-hidden="true"
              />
              <motion.aside
                initial={{ x: -280 }}
                animate={{ x: 0 }}
                exit={{ x: -280 }}
                transition={{ duration: 0.2, ease: [0.22, 1, 0.36, 1] }}
                aria-label="Mobile clinical navigation"
                className="fixed inset-y-0 left-0 z-50 flex w-64 flex-col border-r border-[var(--border)] bg-[var(--surface)] shadow-[var(--shadow-lg)] lg:hidden"
              >
                <div className="flex items-center justify-end border-b border-[var(--border)] px-4 py-2.5">
                  <Button
                    variant="ghost"
                    size="icon"
                    onClick={() => setMobileOpen(false)}
                    aria-label="Close navigation menu"
                  >
                    <X className="h-4 w-4" />
                  </Button>
                </div>
                <SidebarContent pathname={pathname} collapsed={false} />
              </motion.aside>
            </>
          )}
        </AnimatePresence>

        {/* Main Content Column */}
        <div className="flex min-w-0 flex-1 flex-col">
          {/* Glassmorphic Top Header */}
          <header className="glass-panel sticky top-0 z-30 border-b border-[var(--glass-border)]">
            <div className="mx-auto flex h-14 max-w-7xl items-center justify-between gap-4 px-4 sm:px-6">
              <div className="flex min-w-0 items-center gap-3">
                <Button
                  variant="ghost"
                  size="icon"
                  className="lg:hidden"
                  onClick={() => setMobileOpen(true)}
                  aria-label="Open navigation menu"
                >
                  <Menu className="h-5 w-5" />
                </Button>

                <div className="min-w-0">
                  <nav
                    aria-label="Breadcrumb"
                    className="flex items-center gap-1 text-xs text-[var(--foreground-muted)]"
                  >
                    {meta.breadcrumbs.map((bc, idx) => (
                      <span key={bc.label} className="flex items-center gap-1 truncate">
                        {idx > 0 && (
                          <ChevronRight className="h-3 w-3 shrink-0 text-[var(--foreground-subtle)]" />
                        )}
                        {bc.href ? (
                          <Link
                            href={bc.href}
                            className="hover:text-[var(--foreground)] transition-colors"
                          >
                            {bc.label}
                          </Link>
                        ) : (
                          <span className="truncate font-medium text-[var(--foreground)]">
                            {bc.label}
                          </span>
                        )}
                      </span>
                    ))}
                  </nav>
                </div>
              </div>

              <div className="flex shrink-0 items-center gap-2.5">
                <Badge variant="info" className="hidden sm:inline-flex">
                  <ShieldCheck className="h-3.5 w-3.5" />
                  Decision support only · clinician decides
                </Badge>
                <Badge variant="neutral" className="type-data">
                  Prototype
                </Badge>
              </div>
            </div>
          </header>

          {/* Route Content */}
          <main className="mx-auto w-full max-w-7xl flex-1 p-4 sm:p-6">
            {children}
          </main>
        </div>
      </div>
    </TooltipProvider>
  );
}

function SidebarContent({
  pathname,
  collapsed,
  onToggleCollapse,
}: {
  pathname: string;
  collapsed: boolean;
  onToggleCollapse?: () => void;
}) {
  return (
    <div className="flex h-full flex-col">
      {/* Brand Header */}
      <div
        className={cn(
          "flex h-14 items-center border-b border-[var(--border)] px-3.5",
          collapsed ? "justify-center" : "justify-between"
        )}
      >
        <Link
          href="/"
          className={cn(
            "flex items-center gap-2.5 overflow-hidden",
            collapsed && "justify-center"
          )}
        >
          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-[var(--radius-md)] bg-[var(--primary)] text-sm font-bold text-[var(--primary-foreground)] shadow-[var(--shadow-sm)]">
            M
          </div>
          {!collapsed && (
            <div className="min-w-0">
              <div className="truncate text-sm font-semibold tracking-tight text-[var(--foreground)]">
                MediSentry
              </div>
              <div className="truncate text-[10px] text-[var(--foreground-subtle)]">
                Clinical Safety Platform
              </div>
            </div>
          )}
        </Link>

        {onToggleCollapse && !collapsed && (
          <Button
            variant="ghost"
            size="icon"
            onClick={onToggleCollapse}
            aria-label="Collapse sidebar"
            className="h-8 w-8 text-[var(--foreground-muted)]"
          >
            <PanelLeftClose className="h-4 w-4" />
          </Button>
        )}
      </div>

      {/* Expand button when collapsed */}
      {onToggleCollapse && collapsed && (
        <div className="flex justify-center border-b border-[var(--border)] py-2">
          <Button
            variant="ghost"
            size="icon"
            onClick={onToggleCollapse}
            aria-label="Expand sidebar"
            className="h-8 w-8 text-[var(--foreground-muted)]"
          >
            <PanelLeftOpen className="h-4 w-4" />
          </Button>
        </div>
      )}

      {/* Navigation Links */}
      <nav className="flex-1 space-y-1 overflow-y-auto px-2.5 py-3">
        {WORKSPACE_NAV.map((item) => {
          const Icon = item.icon;
          const active = isNavActive(pathname, item);

          if (!item.available) {
            const disabledNode = (
              <div
                key={item.id}
                aria-disabled="true"
                className={cn(
                  "flex items-center gap-3 rounded-[var(--radius-md)] px-2.5 py-2 text-sm text-[var(--foreground-subtle)] opacity-60 select-none cursor-not-allowed",
                  collapsed && "justify-center px-2"
                )}
              >
                <Icon className="h-4 w-4 shrink-0" />
                {!collapsed && (
                  <>
                    <span className="truncate">{item.label}</span>
                    {item.badge && (
                      <span className="ml-auto rounded-[var(--radius-xs)] border border-[var(--border)] bg-[var(--surface-sunken)] px-1.5 py-0.5 text-[10px] font-medium">
                        {item.badge}
                      </span>
                    )}
                  </>
                )}
              </div>
            );

            if (collapsed) {
              return (
                <Tooltip key={item.id}>
                  <TooltipTrigger asChild>{disabledNode}</TooltipTrigger>
                  <TooltipContent side="right">
                    {item.label} (coming soon)
                  </TooltipContent>
                </Tooltip>
              );
            }
            return disabledNode;
          }

          const linkNode = (
            <Link
              key={item.id}
              href={item.href}
              aria-current={active ? "page" : undefined}
              className={cn(
                "flex items-center gap-3 rounded-[var(--radius-md)] px-2.5 py-2 text-sm font-medium transition-colors duration-[var(--duration-fast)]",
                active
                  ? "bg-[var(--brand-800)]/70 text-[var(--brand-300)] border border-[var(--glass-border)]"
                  : "text-[var(--foreground-muted)] hover:bg-[var(--surface-raised)] hover:text-[var(--foreground)] border border-transparent",
                collapsed && "justify-center px-2"
              )}
            >
              <Icon className="h-4 w-4 shrink-0" />
              {!collapsed && <span className="truncate">{item.label}</span>}
            </Link>
          );

          if (collapsed) {
            return (
              <Tooltip key={item.id}>
                <TooltipTrigger asChild>{linkNode}</TooltipTrigger>
                <TooltipContent side="right">{item.label}</TooltipContent>
              </Tooltip>
            );
          }

          return linkNode;
        })}
      </nav>

      {/* Clinical Footer */}
      {!collapsed && (
        <div className="border-t border-[var(--border)] p-3">
          <div className="rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-sunken)] p-2.5 text-[11px] leading-relaxed text-[var(--foreground-muted)]">
            <div className="font-semibold text-[var(--foreground)]">
              Clinical Safeguard
            </div>
            Not a replacement for clinical judgment. Verify every finding.
          </div>
        </div>
      )}
    </div>
  );
}
