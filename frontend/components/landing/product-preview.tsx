"use client";

import { useState } from "react";
import Link from "next/link";
import { AnimatePresence, motion } from "framer-motion";
import { ArrowRight, CheckCircle2, ClipboardList, FileSearch, Pill, ShieldAlert, Users } from "lucide-react";
import { Reveal } from "./motion-primitives";

const TABS = [
  {
    id: "overview",
    label: "Overview",
    route: "/",
    title: "Clinical Safety Command Overview",
    subtitle: "Organization-scoped operational queue, alert fatigue metrics, and longitudinal monitoring.",
    highlights: [
      "Live SQL-aggregated review queue & severity breakdown",
      "PostgreSQL Row-Level Security bound per authenticated user",
      "Background monitoring schedules with advisory lock coordination",
    ],
    previewRows: [
      { left: "Open High-Severity Alerts", right: "Prioritized in SQL Workqueue", tone: "amber" },
      { left: "Prescription OCR Queue", right: "Linked to /pharmacy & Patient 360°", tone: "cyan" },
      { left: "Clinical Safeguard", right: "Decision support only · clinician decides", tone: "teal" },
    ],
  },
  {
    id: "patients",
    label: "Patients",
    route: "/patients",
    title: "Patient 360° & Multi-Doctor Consolidation",
    subtitle: "Consolidated medication list, eGFR & pregnancy context, prescriber provenance, and longitudinal timeline.",
    highlights: [
      "Aggregates prescriptions across physician, specialist, and OPD slips",
      "Surfaces cross-entry duplicate generics and missing-data limitations",
      "Displays patient-submitted correction requests from /portal",
    ],
    previewRows: [
      { left: "[SYNTHETIC] Elderly Polypharmacy · eGFR 26", right: "2 active entries · 2 prescribers", tone: "amber" },
      { left: "Glycomet 500 + Metformin SR 500", right: "Duplicate metformin signal flagged", tone: "amber" },
      { left: "Dr. Nair (Cardiology) · Dr. Kulkarni (Ortho)", right: "Provenance preserved", tone: "teal" },
    ],
  },
  {
    id: "intelligence",
    label: "Medication Intelligence",
    route: "/medications",
    title: "Catalogue Identity, ML Ranker & Evidence Graph",
    subtitle: "Search versioned catalogues, inspect combination ingredients, and review calibrated resolver candidates.",
    highlights: [
      "Brand-to-generic and combination strength breakdown",
      "Calibrated ML ranking with HMAC-SHA256 artifact verification",
      "Explicit distinction between resolver score and clinical confirmation",
    ],
    previewRows: [
      { left: "Glycomet-GP 1", right: "glimepiride 1 mg + metformin 500 mg", tone: "cyan" },
      { left: "T croken 500 mg SOS", right: "Ambiguous · Human verification required", tone: "amber" },
      { left: "Governed Evidence Registry", right: "Effective-date & source-version tracked", tone: "teal" },
    ],
  },
  {
    id: "review",
    label: "Safety Review",
    route: "/workqueue",
    title: "Alert Investigation & Append-Only Audit Trail",
    subtitle: "Acknowledge, escalate, assign, or dismiss findings with structured reasons and immutable review history.",
    highlights: [
      "Full drugs involved, triggering patient context, and suggested action",
      "Optimistic concurrency & append-only alert_reviews history",
      "Risk Diff Engine comparing assessments over time",
    ],
    previewRows: [
      { left: "Interaction · acenocoumarol + aceclofenac", right: "Major · Avoid NSAID; check INR", tone: "amber" },
      { left: "Renal Dose · metformin at eGFR 28", right: "Major · Stop below eGFR 30", tone: "amber" },
      { left: "Review Decision History", right: "Reviewer identity + timestamp recorded", tone: "teal" },
    ],
  },
];

export function ProductPreviewSection({ isAuthenticated }: { isAuthenticated: boolean }) {
  const [tabId, setTabId] = useState(TABS[0]!.id);
  const current = TABS.find((t) => t.id === tabId) ?? TABS[0]!;

  return (
    <section id="preview" className="relative z-10 mx-auto max-w-7xl px-5 py-20 sm:px-8">
      <Reveal>
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div className="max-w-3xl">
            <div className="text-xs font-semibold uppercase tracking-[0.18em] text-[#56D9E9]">
              06 · Interactive Product Preview
            </div>
            <h2 className="mt-3 text-3xl font-semibold tracking-tight text-[#DCEBF0] sm:text-4xl">
              Explore the connected MediSentry workspaces.
            </h2>
          </div>
          <Link
            href={isAuthenticated ? current.route : "/login"}
            className="inline-flex items-center gap-2 rounded-xl bg-[#17B8B0] px-4 py-2.5 text-xs font-semibold text-[#07131B] shadow-[0_0_24px_rgba(23,184,176,0.35)] transition-all hover:bg-[#56D9E9]"
          >
            {isAuthenticated ? `Open ${current.label}` : "Sign in to launch workspace"}
            <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        </div>
      </Reveal>

      <div className="mt-8 flex flex-wrap gap-2">
        {TABS.map((t) => (
          <button
            key={t.id}
            type="button"
            onClick={() => setTabId(t.id)}
            className={`rounded-xl border px-4 py-2 text-xs font-medium transition-all ${
              t.id === tabId
                ? "border-[#17B8B0] bg-[#123542]/80 text-[#56D9E9]"
                : "border-[#123542] bg-[#0C202A]/70 text-[#8BA9B8] hover:border-[#17B8B0]/40"
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      <AnimatePresence mode="wait">
        <motion.div
          key={current.id}
          initial={{ opacity: 0, y: 12 }}
          animate={{ opacity: 1, y: 0 }}
          exit={{ opacity: 0, y: -8 }}
          transition={{ duration: 0.28 }}
          className="mt-5 grid gap-6 rounded-3xl border border-[#123542] bg-[#0C202A]/85 p-6 backdrop-blur-xl lg:grid-cols-[0.95fr_1.05fr]"
        >
          <div className="flex flex-col justify-between space-y-5">
            <div>
              <div className="inline-flex items-center gap-2 text-xs font-semibold text-[#56D9E9]">
                <ClipboardList className="h-4 w-4" />
                Route: <span className="font-mono">{current.route}</span>
              </div>
              <h3 className="mt-2 text-2xl font-semibold text-[#DCEBF0]">{current.title}</h3>
              <p className="mt-2 text-sm text-[#8BA9B8]">{current.subtitle}</p>

              <ul className="mt-5 space-y-2.5 text-xs text-[#DCEBF0]">
                {current.highlights.map((h) => (
                  <li key={h} className="flex items-start gap-2">
                    <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-[#17B8B0]" />
                    <span>{h}</span>
                  </li>
                ))}
              </ul>
            </div>

            <div className="flex flex-wrap gap-2 pt-2">
              <Link
                href={isAuthenticated ? "/clinical" : "/login/clinical"}
                className="inline-flex items-center gap-1.5 rounded-lg border border-[#123542] bg-[#07131B] px-3 py-1.5 text-xs text-[#DCEBF0] hover:border-[#17B8B0]"
              >
                <ShieldAlert className="h-3.5 w-3.5 text-[#56D9E9]" />
                Clinician Portal
              </Link>
              <Link
                href={isAuthenticated ? "/pharmacy" : "/login/pharmacy"}
                className="inline-flex items-center gap-1.5 rounded-lg border border-[#123542] bg-[#07131B] px-3 py-1.5 text-xs text-[#DCEBF0] hover:border-[#17B8B0]"
              >
                <Pill className="h-3.5 w-3.5 text-[#56D9E9]" />
                Pharmacist Portal
              </Link>
              <Link
                href={isAuthenticated ? "/portal" : "/login/patient"}
                className="inline-flex items-center gap-1.5 rounded-lg border border-[#123542] bg-[#07131B] px-3 py-1.5 text-xs text-[#DCEBF0] hover:border-[#17B8B0]"
              >
                <Users className="h-3.5 w-3.5 text-[#56D9E9]" />
                Patient Portal
              </Link>
            </div>
          </div>

          <div className="rounded-2xl border border-[#123542] bg-[#07131B]/95 p-4">
            <div className="mb-3 flex items-center justify-between border-b border-[#123542] pb-2.5 text-[11px] text-[#8BA9B8]">
              <span className="inline-flex items-center gap-1.5 font-mono text-[#56D9E9]">
                <FileSearch className="h-3.5 w-3.5" />
                Illustrative Workspace Snapshot (Synthetic Data)
              </span>
              <span>Live Backend Connected</span>
            </div>
            <div className="space-y-3">
              {current.previewRows.map((row) => (
                <div
                  key={row.left}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#123542] bg-[#0C202A]/90 px-4 py-3 text-xs"
                >
                  <span className="font-medium text-[#DCEBF0]">{row.left}</span>
                  <span
                    className={`rounded-full px-2.5 py-0.5 text-[11px] font-medium ${
                      row.tone === "amber"
                        ? "border border-amber-500/40 bg-amber-500/10 text-amber-300"
                        : row.tone === "cyan"
                        ? "border border-[#56D9E9]/40 bg-[#56D9E9]/10 text-[#56D9E9]"
                        : "border border-[#17B8B0]/40 bg-[#17B8B0]/15 text-[#17B8B0]"
                    }`}
                  >
                    {row.right}
                  </span>
                </div>
              ))}
            </div>
          </div>
        </motion.div>
      </AnimatePresence>
    </section>
  );
}
