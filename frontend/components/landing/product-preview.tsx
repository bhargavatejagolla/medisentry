"use client";

import { useState } from "react";
import Link from "next/link";
import { AnimatePresence, motion } from "framer-motion";
import { ArrowRight, CheckCircle2, ClipboardList, Lock, Pill, ShieldAlert, Users } from "lucide-react";
import { Reveal, SectionHeader } from "./motion-primitives";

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
      { left: "Interaction · acenocoumarol + aceclofenac", right: "Major · Avoid NSAID; check INR", tone: "coral" },
      { left: "Renal Dose · metformin at eGFR 28", right: "Major · Stop below eGFR 30", tone: "amber" },
      { left: "Review Decision History", right: "Reviewer identity + timestamp recorded", tone: "teal" },
    ],
  },
];

export function ProductPreviewSection({ isAuthenticated }: { isAuthenticated: boolean }) {
  const [tabId, setTabId] = useState(TABS[0]!.id);
  const [tilt, setTilt] = useState({ rx: 0, ry: 0 });
  const current = TABS.find((t) => t.id === tabId) ?? TABS[0]!;

  return (
    <section id="preview" className="relative z-10 border-t border-[#123C46]/40 py-20">
      <div className="mx-auto max-w-7xl px-5 sm:px-8">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <SectionHeader
            eyebrow="Interactive Product Preview"
            title="Real clinical workspaces."
            accent="Not static slides."
            subtitle="Illustrative synthetic previews of the live Patient, Pharmacist, and Clinician interfaces."
          />
          <Link
            href={isAuthenticated ? current.route : "/login"}
            className="inline-flex items-center gap-2 rounded-full bg-gradient-to-r from-[#22C7C0] to-[#69D9F0] px-4 py-2.5 text-xs font-semibold text-[#06131C] shadow-[0_0_24px_rgba(34,199,192,0.34)] transition-all hover:brightness-110"
            >
              {isAuthenticated ? `Open ${current.label}` : "Sign in to launch workspace"}
              <ArrowRight className="h-3.5 w-3.5" />
            </Link>
        </div>

        <div className="mt-8 flex flex-wrap gap-2">
          {TABS.map((t) => {
            const selected = t.id === tabId;
            return (
              <button
                key={t.id}
                type="button"
                onClick={() => setTabId(t.id)}
                className={`relative rounded-full border px-4 py-2 text-xs font-semibold transition-colors ${
                  selected
                    ? "border-[#22C7C0]/70 text-[#E8F4F5]"
                    : "border-[#123C46] bg-[#0D2632]/55 text-[#8BA9B8] hover:border-[#22C7C0]/45"
                }`}
              >
                {selected ? (
                  <motion.span
                    layoutId="preview-tab-pill"
                    transition={{ type: "spring", stiffness: 360, damping: 28 }}
                    className="absolute inset-0 -z-10 rounded-full bg-[#123C46]/90 shadow-[0_0_20px_rgba(34,199,192,0.2)]"
                  />
                ) : null}
                {t.label}
              </button>
            );
          })}
        </div>

        <AnimatePresence mode="wait">
          <motion.div
            key={current.id}
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -8 }}
            transition={{ duration: 0.28 }}
            className="glass-optical mt-5 grid gap-6 rounded-3xl p-6 lg:grid-cols-[0.95fr_1.05fr]"
          >
            <div className="flex flex-col justify-between space-y-5">
              <div>
                <div className="inline-flex items-center gap-2 text-xs font-semibold text-[#69D9F0]">
                  <ClipboardList className="h-4 w-4" />
                  Live Route: <span className="font-mono">{current.route}</span>
                </div>
                <h3 className="mt-2 text-2xl font-semibold text-[#E8F4F5]">{current.title}</h3>
                <p className="mt-2 text-sm text-[#8BA9B8]">{current.subtitle}</p>

                <ul className="mt-5 space-y-2.5 text-xs text-[#E8F4F5]">
                  {current.highlights.map((h) => (
                    <li key={h} className="flex items-start gap-2">
                      <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-[#22C7C0]" />
                      <span>{h}</span>
                    </li>
                  ))}
                </ul>
              </div>

              <div className="flex flex-wrap gap-2 pt-2">
                <Link
                  href={isAuthenticated ? "/clinical" : "/login/clinical"}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-[#123C46] bg-[#06131C] px-3 py-1.5 text-xs text-[#E8F4F5] hover:border-[#22C7C0]"
                >
                  <ShieldAlert className="h-3.5 w-3.5 text-[#69D9F0]" />
                  Clinician Portal
                </Link>
                <Link
                  href={isAuthenticated ? "/pharmacy" : "/login/pharmacy"}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-[#123C46] bg-[#06131C] px-3 py-1.5 text-xs text-[#E8F4F5] hover:border-[#22C7C0]"
                >
                  <Pill className="h-3.5 w-3.5 text-[#69D9F0]" />
                  Pharmacist Portal
                </Link>
                <Link
                  href={isAuthenticated ? "/portal" : "/login/patient"}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-[#123C46] bg-[#06131C] px-3 py-1.5 text-xs text-[#E8F4F5] hover:border-[#22C7C0]"
                >
                  <Users className="h-3.5 w-3.5 text-[#69D9F0]" />
                  Patient Portal
                </Link>
              </div>
            </div>

            {/* Framed Browser Window Mockup with Pointer 3D Tilt */}
            <motion.div
              onPointerMove={(e) => {
                const rect = e.currentTarget.getBoundingClientRect();
                const px = (e.clientX - rect.left) / rect.width - 0.5;
                const py = (e.clientY - rect.top) / rect.height - 0.5;
                setTilt({ rx: -py * 6, ry: px * 7 });
              }}
              onPointerLeave={() => setTilt({ rx: 0, ry: 0 })}
              animate={{ rotateX: tilt.rx, rotateY: tilt.ry }}
              transition={{ type: "spring", stiffness: 220, damping: 24 }}
              style={{ transformPerspective: 1000 }}
              className="overflow-hidden rounded-2xl border border-[#123C46] bg-[#06131C] shadow-2xl"
            >
              <div className="flex items-center justify-between border-b border-[#123C46] bg-[#0D2632]/90 px-4 py-2.5 text-[11px] text-[#8BA9B8]">
                <div className="flex items-center gap-1.5">
                  <span className="h-2.5 w-2.5 rounded-full bg-[#F16D83]/80" />
                  <span className="h-2.5 w-2.5 rounded-full bg-[#F5B94C]/80" />
                  <span className="h-2.5 w-2.5 rounded-full bg-[#22C7C0]/80" />
                </div>
                <div className="inline-flex items-center gap-1.5 rounded-md border border-[#123C46] bg-[#06131C] px-2.5 py-0.5 font-mono text-[10px] text-[#69D9F0]">
                  <Lock className="h-2.5 w-2.5" />
                  app.medisentry{current.route}
                </div>
                <span>Synthetic Preview</span>
              </div>

              <div className="space-y-3 p-4">
                {current.previewRows.map((row) => (
                  <div
                    key={row.left}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#123C46] bg-[#0D2632]/75 px-4 py-3 text-xs"
                  >
                    <span className="font-medium text-[#E8F4F5]">{row.left}</span>
                    <span
                      className={`rounded-full px-2.5 py-0.5 text-[11px] font-medium ${
                        row.tone === "coral"
                          ? "border border-[#F16D83]/45 bg-[#F16D83]/10 text-[#F16D83]"
                          : row.tone === "amber"
                          ? "border border-[#F5B94C]/45 bg-[#F5B94C]/10 text-[#F5B94C]"
                          : row.tone === "cyan"
                          ? "border border-[#69D9F0]/45 bg-[#69D9F0]/10 text-[#69D9F0]"
                          : "border border-[#22C7C0]/45 bg-[#22C7C0]/15 text-[#22C7C0]"
                      }`}
                    >
                      {row.right}
                    </span>
                  </div>
                ))}
              </div>
            </motion.div>
          </motion.div>
        </AnimatePresence>
      </div>
    </section>
  );
}
