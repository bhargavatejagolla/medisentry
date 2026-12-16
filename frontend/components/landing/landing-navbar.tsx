"use client";

import Link from "next/link";
import { ArrowRight, ShieldCheck } from "lucide-react";

export function LandingNavbar({ isAuthenticated }: { isAuthenticated: boolean }) {
  return (
    <header className="sticky top-0 z-40 border-b border-[#123C46]/70 bg-[#06131C]/80 backdrop-blur-xl">
      <div className="mx-auto flex max-w-7xl items-center justify-between gap-4 px-5 py-3.5 sm:px-8">
        <Link href="/welcome" className="flex items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg border border-[#22C7C0]/45 bg-[#0D2632] shadow-[0_0_24px_rgba(34,199,192,0.22)]">
            <ShieldCheck className="h-5 w-5 text-[#69D9F0]" />
          </div>
          <div>
            <div className="text-sm font-semibold tracking-[0.18em] text-[#E8F4F5]">MEDISENTRY</div>
            <div className="text-[10px] font-medium tracking-[0.18em] text-[#22C7C0]">
              CLINICAL MEDICATION INTELLIGENCE
            </div>
          </div>
        </Link>

        <nav className="hidden items-center gap-6 text-xs font-medium text-[#8BA9B8] lg:flex">
          <a href="#problem" className="transition-colors hover:text-[#69D9F0]">Fragmentation</a>
          <a href="#workflow" className="transition-colors hover:text-[#69D9F0]">Workflow</a>
          <a href="#resolution" className="transition-colors hover:text-[#A99BFF]">Resolution</a>
          <a href="#safety" className="transition-colors hover:text-[#69D9F0]">Safety</a>
          <a href="#preview" className="transition-colors hover:text-[#69D9F0]">Product</a>
          <a href="#roles" className="transition-colors hover:text-[#69D9F0]">Roles</a>
          <a href="#governance" className="transition-colors hover:text-[#69D9F0]">Governance</a>
        </nav>

        <div className="flex items-center gap-2.5">
          <Link
            href={isAuthenticated ? "/clinical" : "/login"}
            className="hidden rounded-lg border border-[#123C46] bg-[#0D2632]/85 px-3.5 py-2 text-xs font-medium text-[#E8F4F5] transition-colors hover:border-[#22C7C0]/60 sm:inline-flex"
          >
            {isAuthenticated ? "Clinical Workspace" : "Sign in"}
          </Link>
          <Link
            href={isAuthenticated ? "/" : "/login"}
            className="inline-flex items-center gap-1.5 rounded-lg bg-[#22C7C0] px-4 py-2 text-xs font-semibold text-[#06131C] shadow-[0_0_24px_rgba(34,199,192,0.35)] transition-all hover:bg-[#69D9F0]"
          >
            Enter Platform
            <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        </div>
      </div>
    </header>
  );
}
