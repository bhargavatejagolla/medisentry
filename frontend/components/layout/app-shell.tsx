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
  Search,
  ShieldCheck,
  X,
} from "lucide-react";
import { CommandPalette } from "./command-palette";
import { NotificationCenter } from "./notification-center";
import { ProfileMenu } from "./profile-menu";
import { ThemeToggle } from "./theme-toggle";
import { useAuth } from "@/lib/auth-context";
import {
  getRouteMeta,
  isNavActive,
  NAV_SECTIONS,
} from "@/lib/navigation";
import { cn } from "@/lib/utils";
import {
  Badge,
  Button,
  ClinicalLoader,
  PageTransition,
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from "@/components/ui";

const STORAGE_KEY = "medisentry:sidebar-collapsed";

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname() ?? "/";
  const { user, loading: authLoading, organizations, activeOrganizationId } = useAuth();
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [searchOpen, setSearchOpen] = useState(false);

  // Global Ctrl+K / Cmd+K shortcut for Command Palette
  useEffect(() => {
    const onShortcut = (e: KeyboardEvent) => {
      if (!pathname.startsWith("/portal") && (e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setSearchOpen((prev) => !prev);
      }
    };
    window.addEventListener("keydown", onShortcut);
    return () => window.removeEventListener("keydown", onShortcut);
  }, [pathname]);

  useEffect(() => {
    try {
      const saved = window.localStorage.getItem(STORAGE_KEY);
      if (saved === "true") {
        void Promise.resolve().then(() => setCollapsed(true));
      }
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

  useEffect(() => {
    void Promise.resolve().then(() => setMobileOpen(false));
  }, [pathname]);

  useEffect(() => {
    if (!mobileOpen) return;
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setMobileOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => {
      document.body.style.overflow = prevOverflow;
      window.removeEventListener("keydown", onKey);
    };
  }, [mobileOpen]);

  if (pathname.startsWith("/login") || pathname.startsWith("/welcome") || pathname.startsWith("/auth")) {
    return <>{children}</>;
  }

  const meta = getRouteMeta(pathname);
  const isPatientPortal = pathname.startsWith("/portal");

  return (
    <TooltipProvider delayDuration={200}>
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-[var(--radius-md)] focus:bg-[var(--primary)] focus:px-4 focus:py-2 focus:text-sm focus:font-medium focus:text-[var(--primary-foreground)] focus:shadow-[var(--shadow-lg)]"
      >
        Skip to main content
      </a>
      <div className="clinical-ambient-bg flex min-h-screen text-[var(--foreground)]">
        {/* Desktop Sidebar */}
        <aside
          aria-label="Primary clinical navigation"
          className={cn(
            "glass-panel hidden lg:flex lg:flex-col lg:shrink-0 border-r border-[var(--glass-border)] transition-[width] duration-[var(--duration-normal)] ease-[var(--ease-standard)]",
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
                role="dialog"
                aria-modal="true"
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
            <div className="mx-auto flex h-14 max-w-[1600px] items-center justify-between gap-4 px-4 sm:px-6 lg:px-8">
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

                <nav
                  aria-label="Breadcrumb"
                  className="flex min-w-0 items-center gap-1 text-xs text-[var(--foreground-muted)]"
                >
                  {meta.breadcrumbs.map((bc, idx) => (
                    <span
                      key={`${bc.label}-${idx}`}
                      className="flex items-center gap-1 truncate"
                    >
                      {idx > 0 && (
                        <ChevronRight className="h-3 w-3 shrink-0 text-[var(--foreground-subtle)]" />
                      )}
                      {bc.href ? (
                        <Link
                          href={bc.href}
                          className="transition-colors hover:text-[var(--foreground)]"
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

              <div className="flex shrink-0 items-center gap-2">
                {!isPatientPortal && (
                  <>
                    <Button
                      variant="secondary"
                      size="sm"
                      onClick={() => setSearchOpen(true)}
                      aria-label="Open global search"
                      className="hidden h-8 gap-2 text-xs text-[var(--foreground-muted)] md:inline-flex"
                    >
                      <Search className="h-3.5 w-3.5" />
                      <span>Search patients & meds…</span>
                      <kbd className="rounded-[var(--radius-xs)] border border-[var(--border)] bg-[var(--surface-sunken)] px-1.5 py-0.5 text-[10px] font-medium text-[var(--foreground-subtle)]">
                        Ctrl K
                      </kbd>
                    </Button>
                    <Button
                      variant="ghost"
                      size="icon"
                      onClick={() => setSearchOpen(true)}
                      aria-label="Open global search"
                      className="h-8 w-8 md:hidden"
                    >
                      <Search className="h-4 w-4" />
                    </Button>
                    <Badge variant="info" className="hidden lg:inline-flex">
                      <ShieldCheck className="h-3.5 w-3.5" />
                      Decision support only · clinician decides
                    </Badge>
                  </>
                )}
                {isPatientPortal && (
                  <Badge variant="success" className="hidden sm:inline-flex">
                    <ShieldCheck className="h-3.5 w-3.5" />
                    My secure health space
                  </Badge>
                )}
                <ThemeToggle />
                <NotificationCenter />
                <ProfileMenu />
              </div>
            </div>
          </header>

          {!isPatientPortal && <CommandPalette open={searchOpen} onOpenChange={setSearchOpen} />}

          {/* Route Content */}
          <main
            id="main-content"
            key={activeOrganizationId ?? "no-org"}
            tabIndex={-1}
            className="mx-auto w-full max-w-[1600px] flex-1 p-4 outline-none sm:p-6 lg:p-8"
          >
            {pathname.startsWith("/login") || pathname.startsWith("/auth") ? (
              children
            ) : authLoading ? (
              <div className="flex min-h-[45vh] items-center justify-center">
                <ClinicalLoader
                  label="Verifying identity and organization workspace…"
                  sublabel="Checking active session, permissions, and tenant scope"
                />
              </div>
            ) : user && organizations.length === 0 && !pathname.startsWith("/portal") ? (
              <div className="mx-auto max-w-xl rounded-xl border border-[var(--border)] bg-[var(--surface)] p-6 text-center space-y-3">
                <h2 className="text-lg font-semibold">Pending Organization Access</h2>
                <p className="text-sm text-[var(--foreground-muted)]">
                  You are signed in as <strong>{user.email}</strong>, but your account does not belong to an active organization yet.
                </p>
                <p className="text-xs text-[var(--foreground-subtle)]">
                  Ask your organization administrator to assign you a role using User ID: <code>{user.id}</code>
                </p>
              </div>
            ) : (
              <PageTransition routeKey={pathname}>{children}</PageTransition>
            )}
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
  const { activePermissions, activeOrganization } = useAuth();
  const canSeeItem = (id: string, required?: string[]) => {
    if (!activeOrganization || activePermissions.length === 0) {
      return id === "portal";
    }
    if (!required || required.length === 0) return true;
    return required.some((perm) => activePermissions.includes(perm));
  };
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

      {/* Grouped Navigation Sections */}
      <div className="flex-1 space-y-5 overflow-y-auto px-2.5 py-3">
        {NAV_SECTIONS.map((section) => {
          const visibleItems = section.items.filter((item) =>
            canSeeItem(item.id, item.requiredAnyPermissions)
          );
          if (visibleItems.length === 0) return null;
          return (
          <section key={section.id} aria-label={section.label}>
            {!collapsed && (
              <div className="type-overline mb-1.5 px-2.5 text-[var(--foreground-subtle)]">
                {section.label}
              </div>
            )}
            <nav aria-label={section.label} className="space-y-1">
              {visibleItems.map((item) => {
                const Icon = item.icon;
                const active = isNavActive(pathname, item);

                if (!item.available) {
                  const disabledNode = (
                    <div
                      key={item.id}
                      aria-disabled="true"
                      className={cn(
                        "flex cursor-not-allowed select-none items-center gap-3 rounded-[var(--radius-md)] px-2.5 py-2 text-sm text-[var(--foreground-subtle)] opacity-60",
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
                          {item.label} (Planned)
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
                      "relative flex items-center gap-3 rounded-[var(--radius-md)] px-2.5 py-2 text-sm font-medium transition-colors duration-[var(--duration-fast)]",
                      active
                        ? "text-[var(--nav-active-fg)]"
                        : "text-[var(--foreground-muted)] hover:bg-[var(--surface-raised)] hover:text-[var(--foreground)]",
                      collapsed && "justify-center px-2"
                    )}
                  >
                    {active && (
                      <motion.span
                        layoutId="active-nav-pill"
                        transition={{ duration: 0.18, ease: [0.22, 1, 0.36, 1] }}
                        className="absolute inset-0 rounded-[var(--radius-md)] border border-[var(--glass-border)] bg-[var(--nav-active-bg)] shadow-[var(--shadow-sm)]"
                        aria-hidden="true"
                      />
                    )}
                    <Icon className="relative z-10 h-4 w-4 shrink-0" />
                    {!collapsed && (
                      <span className="relative z-10 truncate">{item.label}</span>
                    )}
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
          </section>
          );
        })}
      </div>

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
