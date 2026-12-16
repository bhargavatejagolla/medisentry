"use client";

import Link from "next/link";
import { ArrowRight, Cpu, Database, Lock, ShieldCheck } from "lucide-react";
import { Reveal } from "./motion-primitives";

const GOVERNANCE_PILLARS = [
  {
    icon: Lock,
    title: "PostgreSQL RLS & Least Privilege",
    detail:
      "Patient-level Row-Level Security policies isolate every record, document, and review history row by authenticated user and active organization.",
  },
  {
    icon: Database,
    title: "Governed Evidence & Catalogue Versions",
    detail:
      "Clinical rules, effective dates, and medication catalogue snapshots are versioned and tracked on every assessment finding.",
  },
  {
    icon: ShieldCheck,
    title: "Uncertainty & Human Oversight",
    detail:
      "Missing eGFR, weight, or ambiguous drug matches are surfaced explicitly. MediSentry never claims an incomplete list is safe.",
  },
];

const TECH_STACK = [
  { label: "Backend & Clinical Engine", value: "FastAPI · SQLAlchemy · Deterministic Safety Rules · Alembic" },
  { label: "OCR & Identity Intelligence", value: "PaddleOCR CPU · RapidFuzz · Calibrated ML Ranker (HMAC-SHA256)" },
  { label: "Database & Auth", value: "Supabase PostgreSQL · Row-Level Security · Append-Only Audit Trail" },
  { label: "Frontend Experience", value: "Next.js 16 · TypeScript · Tailwind · Three.js · Framer Motion" },
];

export function GovernanceAndFinalSections({ isAuthenticated }: { isAuthenticated: boolean }) {
  return (
    <>
      <section id="governance" className="relative z-10 mx-auto max-w-7xl px-5 py-20 sm:px-8">
        <Reveal>
          <div className="max-w-3xl">
            <div className="text-xs font-semibold uppercase tracking-[0.18em] text-[#56D9E9]">
              08 · Evidence, Trust &amp; Governance
            </div>
            <h2 className="mt-3 text-3xl font-semibold tracking-tight text-[#DCEBF0] sm:text-4xl">
              Engineered for clinical accountability from database row to UI alert.
            </h2>
          </div>
        </Reveal>

        <div className="mt-10 grid gap-5 md:grid-cols-3">
          {GOVERNANCE_PILLARS.map((g, idx) => {
            const Icon = g.icon;
            return (
              <Reveal key={g.title} delay={idx * 0.08}>
                <div className="h-full rounded-2xl border border-[#123542] bg-[#0C202A]/80 p-6 backdrop-blur-md">
                  <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-[#17B8B0]/40 bg-[#07131B] text-[#56D9E9]">
                    <Icon className="h-5 w-5" />
                  </div>
                  <h3 className="mt-4 text-base font-semibold text-[#DCEBF0]">{g.title}</h3>
                  <p className="mt-2 text-xs leading-relaxed text-[#8BA9B8]">{g.detail}</p>
                </div>
              </Reveal>
            );
          })}
        </div>
      </section>

      <section className="relative z-10 mx-auto max-w-7xl px-5 py-16 sm:px-8">
        <Reveal>
          <div className="rounded-3xl border border-[#123542] bg-[#0C202A]/80 p-6 backdrop-blur-xl sm:p-8">
            <div className="flex flex-wrap items-center justify-between gap-4">
              <div>
                <div className="inline-flex items-center gap-2 text-xs font-semibold uppercase tracking-[0.18em] text-[#56D9E9]">
                  <Cpu className="h-4 w-4" />
                  09 · Real Engineering &amp; Verified HC-04 Performance
                </div>
                <h2 className="mt-2 text-2xl font-semibold text-[#DCEBF0]">
                  Built on verified architecture—not invented AI claims.
                </h2>
              </div>
              <div className="rounded-2xl border border-[#17B8B0]/40 bg-[#07131B] px-5 py-3 text-right">
                <div className="text-[11px] uppercase tracking-wider text-[#8BA9B8]">HC-04 Train Primary Score</div>
                <div className="font-mono text-2xl font-semibold text-[#56D9E9]">0.9423</div>
              </div>
            </div>

            <div className="mt-6 grid gap-3 sm:grid-cols-2">
              {TECH_STACK.map((item) => (
                <div key={item.label} className="rounded-xl border border-[#123542] bg-[#07131B]/90 p-4">
                  <div className="text-xs font-semibold text-[#56D9E9]">{item.label}</div>
                  <div className="mt-1 text-xs text-[#DCEBF0]">{item.value}</div>
                </div>
              ))}
            </div>
          </div>
        </Reveal>
      </section>

      <section className="relative z-10 mx-auto max-w-7xl px-5 pb-24 pt-12 sm:px-8">
        <Reveal>
          <div className="rounded-3xl border border-[#17B8B0]/40 bg-gradient-to-br from-[#0C202A] via-[#0C202A]/90 to-[#123542]/70 p-8 text-center shadow-[0_0_80px_rgba(23,184,176,0.16)] sm:p-12">
            <div className="text-xs font-semibold uppercase tracking-[0.18em] text-[#56D9E9]">
              10 · Begin Clinical Review
            </div>
            <h2 className="mt-3 text-3xl font-semibold text-[#DCEBF0] sm:text-4xl">
              See every prescription. Catch serious risks. Keep clinicians in control.
            </h2>
            <p className="mx-auto mt-3 max-w-2xl text-sm text-[#8BA9B8]">
              Enter the MediSentry workspace for Patient, Pharmacist, or Clinician workflows.
            </p>
            <div className="mt-7 flex flex-wrap justify-center gap-3.5">
              <Link
                href={isAuthenticated ? "/clinical" : "/login"}
                className="inline-flex items-center gap-2 rounded-xl bg-[#17B8B0] px-6 py-3 text-sm font-semibold text-[#07131B] shadow-[0_0_28px_rgba(23,184,176,0.38)] transition-all hover:bg-[#56D9E9]"
              >
                {isAuthenticated ? "Enter Clinical Workspace" : "Sign in to MediSentry"}
                <ArrowRight className="h-4 w-4" />
              </Link>
              <Link
                href={isAuthenticated ? "/medications" : "/login/pharmacy"}
                className="inline-flex items-center gap-2 rounded-xl border border-[#123542] bg-[#07131B]/90 px-6 py-3 text-sm font-medium text-[#DCEBF0] hover:border-[#17B8B0]"
              >
                Explore Medication Intelligence
              </Link>
            </div>
          </div>
        </Reveal>
      </section>

      <footer className="relative z-10 border-t border-[#123542] bg-[#07131B]/90 py-8 text-center text-xs text-[#8BA9B8]">
        <div className="mx-auto max-w-7xl px-5 sm:px-8">
          MEDISENTRY · Clinical Medication Safety Intelligence · Decision support only; clinician decides.
        </div>
      </footer>
    </>
  );
}
