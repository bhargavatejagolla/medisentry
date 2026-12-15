"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { AnimatePresence, motion, useScroll, useSpring } from "framer-motion";
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  Brain,
  CheckCircle2,
  ClipboardCheck,
  Database,
  FileSearch,
  GitBranch,
  Lock,
  Pill,
  Play,
  RotateCcw,
  ScanLine,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Stethoscope,
  UserCheck,
  Users,
} from "lucide-react";
import { useAuth } from "@/lib/auth-context";

const SIM_SLIPS = [
  { source: "Physician Rx", raw: "Glycomet-GP 1", resolved: "glimepiride + metformin", tag: "Combo Brand" },
  { source: "OPD Slip", raw: "Tab Metfomin 500", resolved: "metformin (0.94 ML match)", tag: "Misspelling" },
  { source: "Ortho Clinic", raw: "Ibuprofen 400 · eGFR 28", resolved: "NSAID + CKD Stage 4", tag: "Renal Context" },
];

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
    icon: ScanLine,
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
    perms: ["patient.read", "assessment.run", "alert.review"],
    accent: "from-teal-500/20 to-emerald-500/5",
  },
  {
    title: "Pharmacist / Reviewer",
    href: "/login/pharmacist",
    icon: Pill,
    desc: "Verify ambiguous brand/generic resolutions, inspect combination ingredients, and clear review queues.",
    perms: ["patient.update", "alert.review", "audit.read"],
    accent: "from-cyan-500/20 to-sky-500/5",
  },
  {
    title: "Hospital Administrator",
    href: "/login/organization",
    icon: Users,
    desc: "Manage organization memberships, assign RBAC roles, suspend access, and oversee operations.",
    perms: ["membership.read", "membership.role.assign", "organization.manage"],
    accent: "from-indigo-500/20 to-blue-500/5",
  },
  {
    title: "Governance Reviewer",
    href: "/login/governance",
    icon: ShieldCheck,
    desc: "Approve clinical evidence sources, govern feedback datasets, and deploy or roll back signed ML models.",
    perms: ["organization.manage", "audit.read"],
    accent: "from-amber-500/20 to-orange-500/5",
  },
  {
    title: "Compliance Auditor",
    href: "/login/auditor",
    icon: UserCheck,
    desc: "Read-only inspection of assessment provenance, model/evidence versions, and immutable audit logs.",
    perms: ["audit.read", "assessment.read", "alert.read"],
    accent: "from-purple-500/20 to-fuchsia-500/5",
  },
];

const BENTO_FEATURES = [
  {
    title: "PostgreSQL FORCE Row-Level Security",
    body: "Tenant organization boundaries and patient-level access are enforced inside PostgreSQL—verified against NOBYPASSRLS roles.",
    icon: Lock,
    span: "md:col-span-2",
  },
  {
    title: "Published Indian & Global Catalogue",
    body: "Versioned catalogue resolving 1,000+ generics, Indian brands, and fixed-dose combinations with full provenance.",
    icon: Database,
    span: "",
  },
  {
    title: "Knowledge Graph & Evidence Registry",
    body: "Separates catalogue provenance from approved clinical evidence with versioned supersession and jurisdiction filters.",
    icon: GitBranch,
    span: "",
  },
  {
    title: "Strict Clinical Safeguards & PII Quarantine",
    body: "Every finding surfaces confidence, missing-context limitations, and a mandatory clinician-decides safeguard; uncertain feedback PII is quarantined.",
    icon: CheckCircle2,
    span: "md:col-span-2",
  },
];

export default function WelcomeLandingPage() {
  const { user } = useAuth();
  const [activeStep, setActiveStep] = useState(0);
  const [simStage, setSimStage] = useState<0 | 1 | 2 | 3>(3);
  const { scrollYProgress } = useScroll();
  const scaleX = useSpring(scrollYProgress, { stiffness: 140, damping: 24, restDelta: 0.001 });

  useEffect(() => {
    if (simStage === 3) return;
    const t = setTimeout(() => {
      setSimStage((s) => (s < 3 ? ((s + 1) as 0 | 1 | 2 | 3) : 3));
    }, 900);
    return () => clearTimeout(t);
  }, [simStage]);

  const currentStep = PIPELINE_STEPS[activeStep]!;
  const ActiveIcon = currentStep.icon;

  return (
    <div className="relative min-h-screen overflow-hidden bg-[var(--background)] text-[var(--foreground)]">
      {/* Scroll Progress Bar */}
      <motion.div
        style={{ scaleX }}
        className="fixed left-0 right-0 top-0 z-50 h-[3px] origin-left bg-gradient-to-r from-[var(--primary)] via-cyan-400 to-emerald-400"
      />

      {/* Subtle Clinical Grid + Animated Ambient Gradient Orbs */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 opacity-[0.04]"
        style={{
          backgroundImage:
            "linear-gradient(to right, currentColor 1px, transparent 1px), linear-gradient(to bottom, currentColor 1px, transparent 1px)",
          backgroundSize: "48px 48px",
        }}
      />
      <motion.div
        aria-hidden="true"
        animate={{ x: [0, 30, 0], y: [0, -20, 0], scale: [1, 1.08, 1], opacity: [0.3, 0.5, 0.3] }}
        transition={{ duration: 10, repeat: Infinity, ease: "easeInOut" }}
        className="pointer-events-none absolute -left-36 -top-36 h-[560px] w-[560px] rounded-full bg-[var(--primary)]/25 blur-[130px]"
      />
      <motion.div
        aria-hidden="true"
        animate={{ x: [0, -25, 0], y: [0, 25, 0], scale: [1, 1.12, 1], opacity: [0.22, 0.38, 0.22] }}
        transition={{ duration: 12, repeat: Infinity, ease: "easeInOut", delay: 1 }}
        className="pointer-events-none absolute -right-32 top-36 h-[500px] w-[500px] rounded-full bg-cyan-500/20 blur-[140px]"
      />

      {/* Top Glass Header */}
      <header className="sticky top-0 z-30 border-b border-[var(--glass-border)] bg-[var(--background)]/75 backdrop-blur-xl">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-6 py-3.5">
          <Link href="/welcome" className="flex items-center gap-2.5">
            <motion.div
              whileHover={{ rotate: 6, scale: 1.05 }}
              className="flex h-9 w-9 items-center justify-center rounded-xl bg-[var(--primary)] text-white shadow-[var(--shadow-md)]"
            >
              <Activity className="h-5 w-5" />
            </motion.div>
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
              className="rounded-lg border border-[var(--border)] bg-[var(--surface)]/70 px-3.5 py-2 text-xs font-medium transition hover:bg-[var(--surface)]"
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

      <main className="relative z-10 mx-auto max-w-7xl space-y-24 px-6 py-14 sm:py-20">
        {/* Hero Section */}
        <section className="grid items-center gap-10 lg:grid-cols-[1.05fr_0.95fr]">
          <motion.div
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.6, ease: [0.22, 1, 0.36, 1] }}
            className="space-y-6"
          >
            <motion.div
              initial={{ opacity: 0, scale: 0.94 }}
              animate={{ opacity: 1, scale: 1 }}
              transition={{ delay: 0.1, duration: 0.4 }}
              className="inline-flex items-center gap-2 rounded-full border border-[var(--glass-border)] bg-[var(--surface)]/70 px-3.5 py-1.5 text-xs font-medium text-[var(--primary)] backdrop-blur-md"
            >
              <Sparkles className="h-3.5 w-3.5" />
              Clinician-Assisting Medication Safety · Zero Silent Auto-Confirmation
            </motion.div>

            <h1 className="text-4xl font-semibold leading-[1.1] tracking-tight sm:text-5xl lg:text-[3.5rem]">
              Every medication.{" "}
              <span className="bg-gradient-to-r from-[var(--primary)] via-cyan-400 to-emerald-400 bg-clip-text text-transparent">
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
                className="inline-flex items-center gap-2 rounded-xl bg-[var(--primary)] px-5 py-3 text-sm font-semibold text-white shadow-[var(--shadow-lg)] transition hover:translate-y-[-2px] hover:opacity-95"
              >
                Enter Clinician Portal
                <ArrowRight className="h-4 w-4" />
              </Link>
              <Link
                href="/login/pharmacist"
                className="inline-flex items-center gap-2 rounded-xl border border-[var(--glass-border)] bg-[var(--surface)]/70 px-5 py-3 text-sm font-medium backdrop-blur-md transition hover:translate-y-[-2px] hover:bg-[var(--surface)]"
              >
                Pharmacist Review Portal
              </Link>
            </div>

            <p className="text-xs text-[var(--foreground-subtle)]">
              Decision support only · Clinician decides · Never claims an external medication list is &ldquo;safe&rdquo;.
            </p>
          </motion.div>

          {/* Animated Interactive HC-04 Simulation Card */}
          <motion.div
            initial={{ opacity: 0, scale: 0.96, y: 16 }}
            animate={{ opacity: 1, scale: 1, y: 0 }}
            transition={{ duration: 0.65, delay: 0.14, ease: [0.22, 1, 0.36, 1] }}
            className="relative overflow-hidden rounded-2xl border border-[var(--glass-border)] bg-[var(--surface)]/75 p-5 shadow-[var(--shadow-lg)] backdrop-blur-xl"
          >
            {/* Animated Scanner Beam */}
            {simStage < 3 && (
              <motion.div
                aria-hidden="true"
                initial={{ top: "0%" }}
                animate={{ top: ["0%", "95%", "0%"] }}
                transition={{ duration: 2.2, repeat: Infinity, ease: "easeInOut" }}
                className="pointer-events-none absolute left-0 right-0 h-[2px] bg-gradient-to-r from-transparent via-cyan-400 to-transparent opacity-70"
              />
            )}

            <div className="mb-4 flex items-center justify-between">
              <div>
                <span className="text-xs font-semibold uppercase tracking-[0.15em] text-[var(--primary)]">
                  HC-04 Architecture Simulation
                </span>
                <div className="text-[11px] text-[var(--foreground-subtle)]">
                  Illustrative multi-doctor trace (not live patient data)
                </div>
              </div>
              <button
                type="button"
                onClick={() => setSimStage(0)}
                className="inline-flex items-center gap-1 rounded-lg border border-[var(--glass-border)] bg-[var(--surface-sunken)]/70 px-2.5 py-1 text-[11px] font-medium transition hover:border-[var(--primary)]/50"
              >
                {simStage < 3 ? <Play className="h-3 w-3 text-cyan-400" /> : <RotateCcw className="h-3 w-3" />}
                {simStage < 3 ? "Running…" : "Replay Trace"}
              </button>
            </div>

            <div className="space-y-2.5">
              {SIM_SLIPS.map((slip, idx) => (
                <motion.div
                  key={slip.source}
                  initial={{ opacity: 0.4, x: -8 }}
                  animate={{ opacity: 1, x: 0 }}
                  transition={{ delay: idx * 0.1 }}
                  className="rounded-xl border border-[var(--border)] bg-[var(--background)]/70 p-3"
                >
                  <div className="flex items-center justify-between text-[11px] text-[var(--foreground-muted)]">
                    <span>{slip.source}</span>
                    <span className="rounded bg-[var(--surface-sunken)] px-1.5 py-0.5 text-[10px]">{slip.tag}</span>
                  </div>
                  <div className="mt-1 flex flex-wrap items-center justify-between gap-2">
                    <span className="font-mono text-xs font-medium">{slip.raw}</span>
                    <AnimatePresence mode="wait">
                      {simStage >= 1 && (
                        <motion.span
                          initial={{ opacity: 0, scale: 0.9 }}
                          animate={{ opacity: 1, scale: 1 }}
                          className="inline-flex items-center gap-1 rounded-md bg-[var(--primary)]/15 px-2 py-0.5 text-[11px] font-medium text-[var(--primary)]"
                        >
                          <ArrowRight className="h-3 w-3" />
                          {slip.resolved}
                        </motion.span>
                      )}
                    </AnimatePresence>
                  </div>
                </motion.div>
              ))}
            </div>

            <AnimatePresence>
              {simStage >= 2 && (
                <motion.div
                  initial={{ opacity: 0, y: 10 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0 }}
                  className="mt-3 space-y-2 rounded-xl border border-amber-500/35 bg-amber-500/10 p-3.5"
                >
                  <div className="flex items-center gap-2 text-xs font-semibold text-amber-300">
                    <AlertTriangle className="h-4 w-4 shrink-0" />
                    Deterministic Safety Flags Raised
                  </div>
                  <div className="grid gap-1.5 text-[11px] text-[var(--foreground-muted)]">
                    <div>• <strong>Duplicate Therapy</strong>: metformin (Glycomet-GP 1 + Tab Metfomin 500)</div>
                    <div>• <strong>Renal Dose Stop</strong>: metformin with eGFR 28 (&lt; 30 threshold)</div>
                  </div>
                  {simStage >= 3 && (
                    <motion.div
                      initial={{ opacity: 0 }}
                      animate={{ opacity: 1 }}
                      className="flex items-center justify-between border-t border-amber-500/20 pt-2 text-[11px]"
                    >
                      <span className="text-emerald-300">Clinician verification &amp; attestation required</span>
                      <span className="font-mono text-[10px] text-[var(--foreground-subtle)]">ranker-9.2.0</span>
                    </motion.div>
                  )}
                </motion.div>
              )}
            </AnimatePresence>
          </motion.div>
        </section>

        {/* Interactive 5-Stage Pipeline Explorer */}
        <section className="space-y-6">
          <div className="max-w-2xl space-y-2">
            <p className="text-xs font-semibold uppercase tracking-[0.16em] text-[var(--primary)]">
              End-to-End Clinical Workflow
            </p>
            <h2 className="text-2xl font-semibold tracking-tight sm:text-3xl">
              From handwritten slip to auditable clinical decision.
            </h2>
          </div>

          <div className="grid gap-6 lg:grid-cols-[0.95fr_1.05fr]">
            <div className="space-y-2">
              {PIPELINE_STEPS.map((item, idx) => {
                const Icon = item.icon;
                const isActive = idx === activeStep;
                return (
                  <motion.button
                    key={item.id}
                    type="button"
                    whileHover={{ x: 4 }}
                    onClick={() => setActiveStep(idx)}
                    className={`flex w-full items-center gap-3.5 rounded-xl border px-4 py-3 text-left transition ${
                      isActive
                        ? "border-[var(--primary)]/60 bg-[var(--surface)]/90 shadow-[var(--shadow-md)]"
                        : "border-[var(--border)]/60 bg-[var(--surface)]/40 hover:border-[var(--border)]"
                    }`}
                  >
                    <span className="font-mono text-xs font-semibold text-[var(--primary)]">{item.step}</span>
                    <Icon className={`h-4 w-4 shrink-0 ${isActive ? "text-[var(--primary)]" : "text-[var(--foreground-muted)]"}`} />
                    <div className="min-w-0 flex-1">
                      <div className="truncate text-sm font-medium">{item.title}</div>
                      <div className="truncate text-xs text-[var(--foreground-muted)]">{item.subtitle}</div>
                    </div>
                  </motion.button>
                );
              })}
            </div>

            <motion.div
              key={currentStep.id}
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.28 }}
              className="flex flex-col justify-between rounded-2xl border border-[var(--glass-border)] bg-[var(--surface)]/75 p-6 backdrop-blur-xl"
            >
              <div className="space-y-4">
                <div className="flex h-12 w-12 items-center justify-center rounded-2xl border border-[var(--glass-border)] bg-[var(--primary)]/15">
                  <ActiveIcon className="h-6 w-6 text-[var(--primary)]" />
                </div>
                <div>
                  <div className="font-mono text-xs text-[var(--primary)]">STAGE {currentStep.step}</div>
                  <h3 className="mt-1 text-xl font-semibold">{currentStep.title}</h3>
                  <p className="mt-2 text-sm leading-6 text-[var(--foreground-muted)]">{currentStep.detail}</p>
                </div>
              </div>
              <div className="mt-6 flex flex-wrap gap-2">
                {currentStep.tags.map((t) => (
                  <span
                    key={t}
                    className="rounded-lg border border-[var(--glass-border)] bg-[var(--background)]/70 px-3 py-1 text-xs font-medium"
                  >
                    {t}
                  </span>
                ))}
              </div>
            </motion.div>
          </div>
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
                  initial={{ opacity: 0, y: 16 }}
                  whileInView={{ opacity: 1, y: 0 }}
                  viewport={{ once: true, amount: 0.2 }}
                  transition={{ duration: 0.45, delay: idx * 0.06 }}
                  whileHover={{ y: -5, scale: 1.01 }}
                >
                  <Link
                    href={role.href}
                    className={`group flex h-full flex-col justify-between rounded-2xl border border-[var(--glass-border)] bg-gradient-to-br ${role.accent} p-5 backdrop-blur-md transition hover:border-[var(--primary)]/50 hover:shadow-[var(--shadow-lg)]`}
                  >
                    <div>
                      <div className="flex items-center justify-between">
                        <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-[var(--glass-border)] bg-[var(--surface)]/80">
                          <Icon className="h-5 w-5 text-[var(--primary)]" />
                        </div>
                        <ArrowRight className="h-4 w-4 text-[var(--foreground-muted)] transition-transform group-hover:translate-x-1.5 group-hover:text-[var(--primary)]" />
                      </div>
                      <h3 className="mt-4 text-base font-semibold">{role.title}</h3>
                      <p className="mt-1.5 text-xs leading-5 text-[var(--foreground-muted)]">{role.desc}</p>
                    </div>
                    <div className="mt-4 flex flex-wrap gap-1.5">
                      {role.perms.map((p) => (
                        <span
                          key={p}
                          className="rounded border border-[var(--glass-border)] bg-[var(--background)]/50 px-1.5 py-0.5 font-mono text-[10px] text-[var(--foreground-muted)]"
                        >
                          {p}
                        </span>
                      ))}
                    </div>
                  </Link>
                </motion.div>
              );
            })}
          </div>
        </section>

        {/* Bento Engineering & Security Pillars */}
        <section className="grid gap-4 md:grid-cols-3">
          {BENTO_FEATURES.map((pillar, idx) => {
            const Icon = pillar.icon;
            return (
              <motion.div
                key={pillar.title}
                initial={{ opacity: 0, y: 16 }}
                whileInView={{ opacity: 1, y: 0 }}
                viewport={{ once: true, amount: 0.2 }}
                transition={{ duration: 0.45, delay: idx * 0.07 }}
                className={`rounded-2xl border border-[var(--glass-border)] bg-[var(--surface)]/75 p-6 backdrop-blur-md ${pillar.span}`}
              >
                <Icon className="h-5 w-5 text-[var(--primary)]" />
                <h3 className="mt-3 text-base font-semibold">{pillar.title}</h3>
                <p className="mt-1.5 text-xs leading-5 text-[var(--foreground-muted)]">{pillar.body}</p>
              </motion.div>
            );
          })}
        </section>
      </main>
    </div>
  );
}
