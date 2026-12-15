"use client";

import { useState } from "react";
import Link from "next/link";
import { motion } from "framer-motion";
import { useAuth } from "@/lib/auth-context";
import {
  Activity,
  ArrowRight,
  Brain,
  CheckCircle2,
  ClipboardCheck,
  Database,
  FileSearch,
  Lock,
  Pill,
  ShieldAlert,
  ShieldCheck,
  Stethoscope,
  UserCheck,
  Users,
} from "lucide-react";

const PIPELINE_STEPS = [
  {
    id: "intake",
    step: "01",
    title: "Multi-Doctor Rx Intake",
    subtitle: "Physician, specialist & OPD slips consolidated",
    icon: FileSearch,
    detail:
      "Preserves original PDF/image documents in private patient-scoped storage while recording prescriber source and dates.",
    tags: ["Private Storage", "Patient-Scoped RLS"],
  },
  {
    id: "ocr",
    step: "02",
    title: "CPU OCR & Extraction",
    subtitle: "PaddleOCR + layout & field provenance",
    icon: Activity,
    detail:
      "Extracts medication lines, strengths, dosage forms, and frequencies with bounding provenance—never silently auto-promoting OCR text.",
    tags: ["PaddleOCR", "Field Provenance"],
  },
  {
    id: "ml",
    step: "03",
    title: "Medication Identity & ML Ranker",
    subtitle: "Brand-to-generic, combination & ambiguity abstention",
    icon: Brain,
    detail:
      "Resolves Indian brands (e.g. Glycomet-GP) and messy spellings against published catalogue versions using HMAC-signed calibrated ML rankers.",
    tags: ["Abstention Guard", "HMAC-SHA256 Signed"],
  },
  {
    id: "safety",
    step: "04",
    title: "Deterministic Safety Engine",
    subtitle: "Interactions, duplicates, renal eGFR & contraindications",
    icon: ShieldAlert,
    detail:
      "Evaluates verified regimens against deterministic clinical rules, explicit missing-data limitations, and approved evidence references.",
    tags: ["Zero Silent Safe Claims", "Evidence-Backed"],
  },
  {
    id: "review",
    step: "05",
    title: "Clinician Review & Audit",
    subtitle: "Human verification, escalation & immutable history",
    icon: ClipboardCheck,
    detail:
      "Clinicians and pharmacists acknowledge, escalate, or resolve alerts with mandatory rationale and append-only audit trails.",
    tags: ["Human-in-the-Loop", "Append-Only Audit"],
  },
];

const PORTAL_ROLES = [
  {
    title: "Clinician / Physician",
    href: "/login/clinician",
    icon: Stethoscope,
    desc: "Patient 360° charts, consolidated medication timelines, safety assessments, and clinical decisions.",
    accent: "from-teal-500/20 to-emerald-500/5",
  },
  {
    title: "Pharmacist / Reviewer",
    href: "/login/pharmacist",
    icon: Pill,
    desc: "Verify ambiguous brand/generic resolutions, inspect combination ingredients, and clear review queues.",
    accent: "from-cyan-500/20 to-sky-500/5",
  },
  {
    title: "Hospital Administrator",
    href: "/login/organization",
    icon: Users,
    desc: "Manage organization memberships, assign RBAC roles, suspend access, and oversee operations.",
    accent: "from-indigo-500/20 to-blue-500/5",
  },
  {
    title: "Governance Reviewer",
    href: "/login/governance",
    icon: ShieldCheck,
    desc: "Approve clinical evidence sources, govern feedback datasets, and deploy or roll back signed ML models.",
    accent: "from-amber-500/20 to-orange-500/5",
  },
  {
    title: "Compliance Auditor",
    href: "/login/auditor",
    icon: UserCheck,
    desc: "Read-only inspection of assessment provenance, model/evidence versions, and immutable audit logs.",
    accent: "from-purple-500/20 to-fuchsia-500/5",
  },
];

const SAFETY_PILLARS = [
  {
    title: "PostgreSQL Row-Level Security",
    body: "Tenant organization boundaries and patient-level access are enforced inside PostgreSQL with FORCE ROW LEVEL SECURITY.",
    icon: Lock,
  },
  {
    title: "Published Indian & Global Catalogue",
    body: "Versioned medication catalogue resolving generics, Indian brands, and fixed-dose combinations with full provenance.",
    icon: Database,
  },
  {
    title: "Strict Clinical Safeguards",
    body: "Every finding includes confidence, missing-context limitations, and a mandatory clinician-decides safeguard.",
    icon: CheckCircle2,
  },
];

export default function WelcomeLandingPage() {
  const { user } = useAuth();
  const [activeStep, setActiveStep] = useState(0);
  const currentStep = PIPELINE_STEPS[activeStep]!;
  const ActiveIcon = currentStep.icon;

  return (
    <div className="relative min-h-screen overflow-hidden bg-[var(--background)] text-[var(--foreground)]">
      {/* Animated Ambient Gradient Orbs */}
      <motion.div
        aria-hidden="true"
        animate={{ scale: [1, 1.08, 1], opacity: [0.35, 0.5, 0.35] }}
        transition={{ duration: 9, repeat: Infinity, ease: "easeInOut" }}
        className="pointer-events-none absolute -left-32 -top-32 h-[520px] w-[520px] rounded-full bg-[var(--primary)]/20 blur-[120px]"
      />
      <motion.div
        aria-hidden="true"
        animate={{ scale: [1, 1.12, 1], opacity: [0.25, 0.4, 0.25] }}
        transition={{ duration: 11, repeat: Infinity, ease: "easeInOut", delay: 1 }}
        className="pointer-events-none absolute -right-32 top-40 h-[460px] w-[460px] rounded-full bg-cyan-500/15 blur-[130px]"
      />

      {/* Top Glass Header */}
      <header className="sticky top-0 z-30 border-b border-[var(--glass-border)] bg-[var(--background)]/75 backdrop-blur-xl">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-6 py-3.5">
          <Link href="/welcome" className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[var(--primary)] text-white shadow-[var(--shadow-md)]">
              <Activity className="h-5 w-5" />
            </div>
            <div>
              <span className="text-base font-semibold tracking-tight">MediSentry</span>
              <span className="ml-2 hidden rounded-full border border-[var(--glass-border)] bg-[var(--surface)]/70 px-2 py-0.5 text-[10px] font-medium text-[var(--primary)] sm:inline-block">
                HC-04 Clinical Safety Platform
              </span>
            </div>
          </Link>

          <nav className="flex items-center gap-3">
            <Link
              href="/login"
              className="rounded-lg border border-[var(--border)] bg-[var(--surface)]/70 px-3.5 py-2 text-xs font-medium hover:bg-[var(--surface)]"
            >
              Sign in
            </Link>
            <Link
              href={user ? "/" : "/login"}
              prefetch={false}
              className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--primary)] px-4 py-2 text-xs font-semibold text-white shadow-[var(--shadow-sm)] transition hover:opacity-90"
            >
              {user ? "Open Workspace" : "Get Started"}
              <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </nav>
        </div>
      </header>

      <main className="relative z-10 mx-auto max-w-7xl space-y-20 px-6 py-14 sm:py-20">
        {/* Hero Section */}
        <section className="grid items-center gap-10 lg:grid-cols-[1.1fr_0.9fr]">
          <motion.div
            initial={{ opacity: 0, y: 18 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.55, ease: [0.22, 1, 0.36, 1] }}
            className="space-y-6"
          >
            <div className="inline-flex items-center gap-2 rounded-full border border-[var(--glass-border)] bg-[var(--surface)]/70 px-3.5 py-1.5 text-xs font-medium text-[var(--primary)] backdrop-blur-md">
              <ShieldCheck className="h-3.5 w-3.5" />
              Clinician-Assisting Medication Safety · Zero Silent Auto-Confirmation
            </div>

            <h1 className="text-4xl font-semibold leading-[1.12] tracking-tight sm:text-5xl lg:text-[3.4rem]">
              Every medication.{" "}
              <span className="bg-gradient-to-r from-[var(--primary)] to-cyan-400 bg-clip-text text-transparent">
                Every prescriber.
              </span>{" "}
              Every risk accounted for.
            </h1>

            <p className="max-w-2xl text-base leading-7 text-[var(--foreground-muted)]">
              Built for multi-doctor hospital realities: consolidate messy handwritten and clinic prescriptions, resolve
              Indian brands and combinations with calibrated ML &amp; abstention guards, and run deterministic interaction,
              duplicate, renal, and contraindication checks backed by auditable clinical evidence.
            </p>

            <div className="flex flex-wrap items-center gap-3 pt-1">
              <Link
                href="/login/clinician"
                className="inline-flex items-center gap-2 rounded-xl bg-[var(--primary)] px-5 py-3 text-sm font-semibold text-white shadow-[var(--shadow-lg)] transition hover:translate-y-[-1px] hover:opacity-95"
              >
                Enter Clinician Portal
                <ArrowRight className="h-4 w-4" />
              </Link>
              <Link
                href="/login/pharmacist"
                className="inline-flex items-center gap-2 rounded-xl border border-[var(--glass-border)] bg-[var(--surface)]/70 px-5 py-3 text-sm font-medium backdrop-blur-md transition hover:bg-[var(--surface)]"
              >
                Pharmacist Review Portal
              </Link>
            </div>

            <p className="text-xs text-[var(--foreground-subtle)]">
              Decision support only · Clinician decides · Never claims an external medication list is &ldquo;safe&rdquo;.
            </p>
          </motion.div>

          {/* Interactive Animated Pipeline Card */}
          <motion.div
            initial={{ opacity: 0, scale: 0.96, y: 14 }}
            animate={{ opacity: 1, scale: 1, y: 0 }}
            transition={{ duration: 0.6, delay: 0.12, ease: [0.22, 1, 0.36, 1] }}
            className="rounded-2xl border border-[var(--glass-border)] bg-[var(--surface)]/75 p-5 shadow-[var(--shadow-lg)] backdrop-blur-xl"
          >
            <div className="mb-4 flex items-center justify-between">
              <span className="text-xs font-semibold uppercase tracking-[0.15em] text-[var(--primary)]">
                Interactive Safety Pipeline
              </span>
              <span className="text-[11px] text-[var(--foreground-subtle)]">Click any stage</span>
            </div>

            <div className="space-y-2">
              {PIPELINE_STEPS.map((item, idx) => {
                const Icon = item.icon;
                const isActive = idx === activeStep;
                return (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => setActiveStep(idx)}
                    className={`flex w-full items-center gap-3 rounded-xl border px-3.5 py-2.5 text-left transition ${
                      isActive
                        ? "border-[var(--primary)]/50 bg-[var(--primary)]/10 shadow-sm"
                        : "border-transparent bg-[var(--surface-sunken)]/50 hover:border-[var(--border)]"
                    }`}
                  >
                    <span className="font-mono text-xs font-semibold text-[var(--primary)]">{item.step}</span>
                    <Icon className={`h-4 w-4 shrink-0 ${isActive ? "text-[var(--primary)]" : "text-[var(--foreground-muted)]"}`} />
                    <div className="min-w-0 flex-1">
                      <div className="truncate text-sm font-medium">{item.title}</div>
                      <div className="truncate text-xs text-[var(--foreground-muted)]">{item.subtitle}</div>
                    </div>
                  </button>
                );
              })}
            </div>

            <motion.div
              key={currentStep.id}
              initial={{ opacity: 0, y: 6 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.25 }}
              className="mt-4 rounded-xl border border-[var(--glass-border)] bg-[var(--background)]/70 p-4"
            >
              <div className="flex items-center gap-2 text-sm font-semibold">
                <ActiveIcon className="h-4 w-4 text-[var(--primary)]" />
                {currentStep.title}
              </div>
              <p className="mt-1.5 text-xs leading-5 text-[var(--foreground-muted)]">{currentStep.detail}</p>
              <div className="mt-3 flex flex-wrap gap-1.5">
                {currentStep.tags.map((t) => (
                  <span
                    key={t}
                    className="rounded-md border border-[var(--glass-border)] bg-[var(--surface)]/80 px-2 py-0.5 text-[10px] font-medium"
                  >
                    {t}
                  </span>
                ))}
              </div>
            </motion.div>
          </motion.div>
        </section>

        {/* Role-Based Portals */}
        <section className="space-y-6">
          <div className="max-w-2xl space-y-2">
            <p className="text-xs font-semibold uppercase tracking-[0.16em] text-[var(--primary)]">
              Role-Based Hospital Workspaces
            </p>
            <h2 className="text-2xl font-semibold tracking-tight sm:text-3xl">
              One verified identity. Five accountable workspaces.
            </h2>
            <p className="text-sm text-[var(--foreground-muted)]">
              Every portal shares one Supabase Auth &amp; PostgreSQL RBAC authority—permissions and patient-level access
              are enforced at both the FastAPI and database RLS layers.
            </p>
          </div>

          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {PORTAL_ROLES.map((role, idx) => {
              const Icon = role.icon;
              return (
                <motion.div
                  key={role.title}
                  initial={{ opacity: 0, y: 14 }}
                  whileInView={{ opacity: 1, y: 0 }}
                  viewport={{ once: true, amount: 0.2 }}
                  transition={{ duration: 0.4, delay: idx * 0.05 }}
                  whileHover={{ y: -4 }}
                >
                  <Link
                    href={role.href}
                    className={`group block h-full rounded-2xl border border-[var(--glass-border)] bg-gradient-to-br ${role.accent} p-5 backdrop-blur-md transition hover:border-[var(--primary)]/50 hover:shadow-[var(--shadow-lg)]`}
                  >
                    <div className="flex items-center justify-between">
                      <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-[var(--glass-border)] bg-[var(--surface)]/80">
                        <Icon className="h-5 w-5 text-[var(--primary)]" />
                      </div>
                      <ArrowRight className="h-4 w-4 text-[var(--foreground-muted)] transition-transform group-hover:translate-x-1 group-hover:text-[var(--primary)]" />
                    </div>
                    <h3 className="mt-4 text-base font-semibold">{role.title}</h3>
                    <p className="mt-1.5 text-xs leading-5 text-[var(--foreground-muted)]">{role.desc}</p>
                  </Link>
                </motion.div>
              );
            })}
          </div>
        </section>

        {/* Security & Engineering Pillars */}
        <section className="grid gap-4 md:grid-cols-3">
          {SAFETY_PILLARS.map((pillar, idx) => {
            const Icon = pillar.icon;
            return (
              <motion.div
                key={pillar.title}
                initial={{ opacity: 0, y: 14 }}
                whileInView={{ opacity: 1, y: 0 }}
                viewport={{ once: true, amount: 0.2 }}
                transition={{ duration: 0.4, delay: idx * 0.08 }}
                className="rounded-2xl border border-[var(--glass-border)] bg-[var(--surface)]/70 p-5 backdrop-blur-md"
              >
                <Icon className="h-5 w-5 text-[var(--primary)]" />
                <h3 className="mt-3 text-sm font-semibold">{pillar.title}</h3>
                <p className="mt-1.5 text-xs leading-5 text-[var(--foreground-muted)]">{pillar.body}</p>
              </motion.div>
            );
          })}
        </section>
      </main>
    </div>
  );
}
