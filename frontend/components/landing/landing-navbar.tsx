"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { AnimatePresence, motion } from "framer-motion";
import { Activity, ArrowRight, Menu, X } from "lucide-react";

const NAV_ITEMS = [
  { id: "problem", href: "#problem", label: "Problem" },
  { id: "workflow", href: "#workflow", label: "Workflow" },
  { id: "resolution", href: "#resolution", label: "Resolution" },
  { id: "safety", href: "#safety", label: "Safety" },
  { id: "preview", href: "#preview", label: "Product" },
  { id: "roles", href: "#roles", label: "Roles" },
  { id: "governance", href: "#governance", label: "Governance" },
];

export function LandingNavbar({ isAuthenticated }: { isAuthenticated: boolean }) {
  const [scrolled, setScrolled] = useState(false);
  const [activeId, setActiveId] = useState<string>("problem");
  const [mobileOpen, setMobileOpen] = useState(false);

  useEffect(() => {
    const onScroll = () => {
      setScrolled(window.scrollY > 24);
    };
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  useEffect(() => {
    const sections = NAV_ITEMS.map((item) => document.getElementById(item.id)).filter(
      Boolean,
    ) as HTMLElement[];
    if (!sections.length) return;

    const observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (entry.isIntersecting) {
            setActiveId(entry.target.id);
          }
        }
      },
      { rootMargin: "-35% 0px -55% 0px", threshold: 0.01 },
    );

    for (const sec of sections) observer.observe(sec);
    return () => observer.disconnect();
  }, []);

  return (
    <header
      className={`sticky top-0 z-40 transition-all duration-300 ${
        scrolled
          ? "border-b border-[#123C46]/80 bg-[#06131C]/88 shadow-[0_8px_32px_rgba(0,0,0,0.35)] backdrop-blur-xl"
          : "border-b border-transparent bg-[#06131C]/35 backdrop-blur-md"
      }`}
    >
      <div className="mx-auto flex max-w-7xl items-center justify-between gap-4 px-5 py-3.5 sm:px-8">
        <Link href="/welcome" className="group flex items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl border border-[#22C7C0]/45 bg-[#0D2632]/90 shadow-[0_0_24px_rgba(34,199,192,0.22)] transition-transform duration-200 group-hover:scale-105">
            <Activity className="h-4.5 w-4.5 text-[#69D9F0]" />
          </div>
          <div>
            <div className="text-sm font-semibold tracking-[0.18em] text-[#E8F4F5]">
              MEDISENTRY
            </div>
            <div className="text-[10px] font-medium tracking-[0.16em] text-[#22C7C0]">
              CLINICAL MEDICATION INTELLIGENCE
            </div>
          </div>
        </Link>

        <nav className="hidden items-center gap-1 text-xs font-medium text-[#8BA9B8] lg:flex">
          {NAV_ITEMS.map((item) => {
            const isActive = activeId === item.id;
            return (
              <a
                key={item.href}
                href={item.href}
                className={`relative rounded-full px-3 py-1.5 transition-colors ${
                  isActive ? "text-[#E8F4F5]" : "hover:text-[#E8F4F5]"
                }`}
              >
                {item.label}
                {isActive ? (
                  <motion.span
                    layoutId="landing-nav-indicator"
                    transition={{ type: "spring", stiffness: 380, damping: 30 }}
                    className="absolute inset-x-3 -bottom-0.5 h-[2px] rounded-full bg-gradient-to-r from-[#22C7C0] to-[#69D9F0]"
                  />
                ) : null}
              </a>
            );
          })}
        </nav>

        <div className="flex items-center gap-2.5">
          <Link
            href={isAuthenticated ? "/clinical" : "/login"}
            className="hidden rounded-full border border-[#123C46] bg-[#0D2632]/85 px-4 py-2 text-xs font-medium text-[#E8F4F5] transition-colors hover:border-[#22C7C0]/60 sm:inline-flex"
          >
            {isAuthenticated ? "Clinical Workspace" : "Sign in"}
          </Link>
          <Link
            href={isAuthenticated ? "/" : "/login"}
            className="inline-flex items-center gap-1.5 rounded-full bg-gradient-to-r from-[#22C7C0] to-[#69D9F0] px-4 py-2 text-xs font-semibold text-[#06131C] shadow-[0_0_24px_rgba(34,199,192,0.34)] transition-all hover:brightness-110"
          >
            Enter Platform
            <ArrowRight className="h-3.5 w-3.5" />
          </Link>
          <button
            type="button"
            aria-label={mobileOpen ? "Close navigation menu" : "Open navigation menu"}
            aria-expanded={mobileOpen}
            onClick={() => setMobileOpen((v) => !v)}
            className="inline-flex h-9 w-9 items-center justify-center rounded-xl border border-[#123C46] bg-[#0D2632]/80 text-[#E8F4F5] lg:hidden"
          >
            {mobileOpen ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}
          </button>
        </div>
      </div>

      <AnimatePresence>
        {mobileOpen ? (
          <motion.div
            initial={{ opacity: 0, height: 0 }}
            animate={{ opacity: 1, height: "auto" }}
            exit={{ opacity: 0, height: 0 }}
            transition={{ duration: 0.22 }}
            className="overflow-hidden border-t border-[#123C46]/70 bg-[#06131C]/95 backdrop-blur-xl lg:hidden"
          >
            <div className="mx-auto flex max-w-7xl flex-col gap-1 px-5 py-4">
              {NAV_ITEMS.map((item) => (
                <a
                  key={item.href}
                  href={item.href}
                  onClick={() => setMobileOpen(false)}
                  className={`rounded-xl px-3 py-2 text-sm font-medium transition-colors ${
                    activeId === item.id
                      ? "bg-[#0D2632] text-[#69D9F0]"
                      : "text-[#9BB7C6] hover:bg-[#0D2632]/60 hover:text-[#E8F4F5]"
                  }`}
                >
                  {item.label}
                </a>
              ))}
              <Link
                href={isAuthenticated ? "/clinical" : "/login"}
                onClick={() => setMobileOpen(false)}
                className="mt-2 rounded-xl border border-[#123C46] bg-[#0D2632] px-3 py-2 text-center text-sm font-medium text-[#E8F4F5]"
              >
                {isAuthenticated ? "Clinical Workspace" : "Sign in"}
              </Link>
            </div>
          </motion.div>
        ) : null}
      </AnimatePresence>
    </header>
  );
}
