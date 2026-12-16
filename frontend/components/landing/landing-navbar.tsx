"use client";

import Link from "next/link";
import { Activity, ArrowRight } from "lucide-react";

const NAV_ITEMS = [
  { href: "#problem", label: "Problem" },
  { href: "#workflow", label: "Workflow" },
  { href: "#resolution", label: "Resolution" },
  { href: "#safety", label: "Safety" },
  { href: "#preview", label: "Product" },
  { href: "#roles", label: "Roles" },
  { href: "#governance", label: "Governance" },
];

export function LandingNavbar({ isAuthenticated }: { isAuthenticated: boolean }) {
  return (
    <header className="sticky top-0 z-40 border-b border-[#123C46]/70 bg-[#06131C]/80 backdrop-blur-xl">
      <div className="mx-auto flex max-w-7xl items-center justify-between gap-4 px-5 py-3.5 sm:px-8">
        <Link href="/welcome" className="group flex items-center gap-3">
          <div className="relative flex h-9 w-9 items-center justify-center rounded-xl border border-[#22C7C0]/45 bg-[#0D2632] shadow-[0_0_24px_rgba(34,199,192,0.24)] transition-transform duration-300 group-hover:scale-105">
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

        <nav className="hidden items-center gap-6 text-xs font-medium text-[#8BA9B8] lg:flex">
          {NAV_ITEMS.map((item) => (
            <a
              key={item.href}
              href={item.href}
              className="relative py-1 transition-colors hover:text-[#E8F4F5]"
            >
              {item.label}
            </a>
          ))}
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
            className="inline-flex items-center gap-1.5 rounded-full bg-gradient-to-r from-[#22C7C0] to-[#69D9F0] px-4 py-2 text-xs font-semibold text-[#06131C] shadow-[0_0_24px_rgba(34,199,192,0.38)] transition-all hover:brightness-110"
          >
            Enter Platform
            <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        </div>
      </div>
    </header>
  );
}
