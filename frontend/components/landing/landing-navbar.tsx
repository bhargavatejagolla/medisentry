"use client";

import Link from "next/link";
import { ArrowRight, ShieldCheck } from "lucide-react";

export function LandingNavbar({ isAuthenticated }: { isAuthenticated: boolean }) {
  return (
    <header className="sticky top-0 z-40 border-b border-[#123542]/80 bg-[#07131B]/80 backdrop-blur-xl">
      <div className="mx-auto flex max-w-7xl items-center justify-between gap-4 px-5 py-3.5 sm:px-8">
        <Link href="/welcome" className="flex items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg border border-[#17B8B0]/40 bg-[#0C202A] shadow-[0_0_20px_rgba(23,184,176,0.22)]">
            <ShieldCheck className="h-5 w-5 text-[#56D9E9]" />
          </div>
          <div>
            <div className="text-sm font-semibold tracking-[0.16em] text-[#DCEBF0]">MEDISENTRY</div>
            <div className="text-[10px] font-medium tracking-[0.18em] text-[#17B8B0]">
              CLINICAL MEDICATION INTELLIGENCE
            </div>
          </div>
        </Link>

        <nav className="hidden items-center gap-6 text-xs font-medium text-[#8BA9B8] lg:flex">
          <a href="#problem" className="transition-colors hover:text-[#56D9E9]">Problem</a>
          <a href="#workflow" className="transition-colors hover:text-[#56D9E9]">Workflow</a>
          <a href="#resolution" className="transition-colors hover:text-[#56D9E9]">Resolution</a>
          <a href="#safety" className="transition-colors hover:text-[#56D9E9]">Safety</a>
          <a href="#preview" className="transition-colors hover:text-[#56D9E9]">Preview</a>
          <a href="#roles" className="transition-colors hover:text-[#56D9E9]">Roles</a>
          <a href="#governance" className="transition-colors hover:text-[#56D9E9]">Governance</a>
        </nav>

        <div className="flex items-center gap-2.5">
          <Link
            href={isAuthenticated ? "/clinical" : "/login"}
            className="hidden rounded-lg border border-[#123542] bg-[#0C202A]/80 px-3.5 py-2 text-xs font-medium text-[#DCEBF0] transition-colors hover:border-[#17B8B0]/60 sm:inline-flex"
          >
            {isAuthenticated ? "Clinical Workspace" : "Sign in"}
          </Link>
          <Link
            href={isAuthenticated ? "/" : "/login"}
            className="inline-flex items-center gap-1.5 rounded-lg bg-[#17B8B0] px-4 py-2 text-xs font-semibold text-[#07131B] shadow-[0_0_24px_rgba(23,184,176,0.35)] transition-all hover:bg-[#56D9E9]"
          >
            Enter Platform
            <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        </div>
      </div>
    </header>
  );
}
