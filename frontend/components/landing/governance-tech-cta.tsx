"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { ArrowRight, Cpu, Database, Lock, ShieldCheck } from "lucide-react";
import CursorGrid from "@/components/ui/cursor-grid";
import GradientText from "@/components/ui/gradient-text";
import { Reveal, SectionHeader } from "./motion-primitives";

const BrandRevealScene = dynamic(
  () => import("./brand-reveal-scene").then((mod) => mod.BrandRevealScene),
  { ssr: false }
);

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
  { label: "Backend & Clinical Engine", value: "FastAPI · Python Deterministic Engine · SQLAlchemy · Alembic" },
  { label: "OCR & Identity Intelligence", value: "PaddleOCR CPU · RapidFuzz · Calibrated ML Ranker (HMAC-SHA256)" },
  { label: "Database & Security", value: "Supabase PostgreSQL · Row-Level Security · Append-Only Audit Trail" },
  { label: "Frontend Experience", value: "Next.js 16 · TypeScript · Tailwind · Three.js · Framer Motion" },
];

export function GovernanceAndFinalSections({ isAuthenticated }: { isAuthenticated: boolean }) {
  return (
    <>
      <section id="governance" className="relative z-10 overflow-hidden border-t border-[#123C46]/40 py-20">
        {/* Scoped CursorGrid only in Governance & Engineering (no 3D models here) */}
        <div aria-hidden="true" className="pointer-events-none absolute inset-0 -z-10 opacity-70">
          <CursorGrid
            cellSize={56}
            color="#22C7C0"
            gridColor="#69D9F0"
            highlight="area"
            gridStyle="crosses"
            radius={140}
            holdTime={300}
            fadeDuration={650}
            maxOpacity={0.38}
            fillOpacity={0.03}
            gridOpacity={0.055}
            spotlight={0.4}
            ambient={0.08}
            edgeFade={0.28}
            clickPulse={false}
            dpr={1.5}
          />
        </div>
        <div className="mx-auto max-w-7xl px-5 sm:px-8">
          <div className="flex flex-wrap items-end justify-between gap-4">
            <SectionHeader
              eyebrow="Governance & Engineering"
              title="Every decision has evidence,"
              accent="provenance, and accountability."
            />
            <div className="rounded-2xl border border-[#22C7C0]/40 bg-[#0D2632]/75 px-5 py-3 text-right backdrop-blur-md">
              <div className="text-[10px] font-semibold uppercase tracking-wider text-[#8BA9B8]">
                HC-04 Train Primary Score
              </div>
              <div className="font-mono text-2xl font-semibold text-[#69D9F0]">
                0.9423
              </div>
            </div>
          </div>

          <div className="mt-10 grid gap-4 md:grid-cols-3">
            {GOVERNANCE_PILLARS.map((g, idx) => {
              const Icon = g.icon;
              return (
                <Reveal key={g.title} delay={idx * 0.08}>
                  <div className="glass-frosted h-full rounded-2xl p-6">
                    <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-[#22C7C0]/40 bg-[#06131C] text-[#69D9F0]">
                      <Icon className="h-5 w-5" />
                    </div>
                    <h3 className="mt-4 text-base font-semibold text-[#E8F4F5]">{g.title}</h3>
                    <p className="mt-2 text-xs leading-relaxed text-[#8BA9B8]">{g.detail}</p>
                  </div>
                </Reveal>
              );
            })}
          </div>

          <Reveal delay={0.14}>
            <div className="mt-6 grid gap-3 rounded-2xl border border-[#123C46]/80 bg-[#0D2632]/55 p-4 backdrop-blur-xl sm:grid-cols-2 lg:grid-cols-4">
              {TECH_STACK.map((item) => (
                <div key={item.label} className="rounded-xl border border-[#123C46]/70 bg-[#06131C]/75 p-3.5">
                  <div className="flex items-center gap-1.5 text-[11px] font-semibold text-[#69D9F0]">
                    <Cpu className="h-3.5 w-3.5" />
                    {item.label}
                  </div>
                  <div className="mt-1.5 text-xs text-[#E8F4F5]">{item.value}</div>
                </div>
              ))}
            </div>
          </Reveal>
        </div>
      </section>

      {/* 10. Final Massive MEDISENTRY Brand Reveal — seamlessly blended into continuous backdrop */}
      <section className="relative z-10 overflow-hidden bg-gradient-to-b from-transparent via-[#051018]/65 to-[#040B10]/95 pb-14 pt-24">
        <div
          aria-hidden="true"
          className="pointer-events-none absolute left-1/2 top-16 h-[420px] w-[620px] -translate-x-1/2 rounded-full bg-[#22C7C0]/10 blur-[140px]"
        />
        <div className="pointer-events-none absolute inset-0 opacity-75">
          <BrandRevealScene />
        </div>
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-x-0 bottom-0 h-48 bg-gradient-to-t from-[#22C7C0]/12 via-[#06131C]/40 to-transparent"
        />

        <div className="relative z-10 mx-auto max-w-7xl px-5 text-center sm:px-8">
          <Reveal>
            <div className="text-xs font-semibold uppercase tracking-[0.22em] text-[#22C7C0]">
              Clinical Medication Intelligence
            </div>
            <h2 className="mx-auto mt-4 max-w-3xl text-3xl font-semibold tracking-tight text-[#E8F4F5] sm:text-5xl">
              Every medication matters. Every decision deserves clarity.
            </h2>

            <div className="mt-8 flex flex-wrap justify-center gap-3.5">
              <Link
                href={isAuthenticated ? "/clinical" : "/login"}
                className="inline-flex items-center gap-2 rounded-xl bg-[#22C7C0] px-6 py-3 text-sm font-semibold text-[#06131C] shadow-[0_0_32px_rgba(34,199,192,0.4)] transition-all hover:bg-[#69D9F0]"
              >
                {isAuthenticated ? "Enter Clinical Workspace" : "Sign in to MediSentry"}
                <ArrowRight className="h-4 w-4" />
              </Link>
              <Link
                href={isAuthenticated ? "/medications" : "/login/pharmacy"}
                className="inline-flex items-center gap-2 rounded-xl border border-[#123C46] bg-[#0D2632]/90 px-6 py-3 text-sm font-medium text-[#E8F4F5] hover:border-[#22C7C0]"
              >
                Explore Medication Intelligence
              </Link>
            </div>
          </Reveal>

          {/* Massive Full-Width MEDISENTRY Wordmark */}
          <div className="mt-16 select-none">
            <GradientText
              colors={["#E8F4F5", "#69D9F0", "#22C7C0"]}
              animationSpeed={9}
              variant="linear"
              glow={0.26}
              followPointer
              className="font-display text-[clamp(3.2rem,14vw,11.5rem)] font-bold leading-none tracking-[0.06em]"
            >
              MEDISENTRY
            </GradientText>
            <div className="mt-3 text-xs font-semibold tracking-[0.34em] text-[#8BA9B8]">
              CLINICAL MEDICATION INTELLIGENCE
            </div>
          </div>

          <footer className="mt-14 flex flex-wrap items-center justify-between gap-4 border-t border-[#123C46]/70 pt-6 text-xs text-[#8BA9B8]">
            <span>© {new Date().getFullYear()} MediSentry · Decision support only; clinician decides.</span>
            <div className="flex flex-wrap items-center gap-5">
              <Link href="/clinical" className="hover:text-[#69D9F0]">Clinician</Link>
              <Link href="/pharmacy" className="hover:text-[#69D9F0]">Pharmacist</Link>
              <Link href="/portal" className="hover:text-[#69D9F0]">Patient Portal</Link>
              <a
                href="https://github.com/bhargavatejagolla/medisentry"
                target="_blank"
                rel="noreferrer"
                className="hover:text-[#69D9F0]"
              >
                GitHub
              </a>
            </div>
          </footer>
        </div>
      </section>
    </>
  );
}
