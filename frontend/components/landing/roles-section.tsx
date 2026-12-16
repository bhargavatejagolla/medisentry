"use client";

import Link from "next/link";
import { ArrowRight, Pill, Stethoscope, Users } from "lucide-react";
import { Reveal } from "./motion-primitives";

const ROLES = [
  {
    title: "Patient",
    badge: "Extended Product Capability",
    icon: Users,
    href: "/login/patient",
    authedHref: "/portal",
    points: [
      "View consolidated medication history across prescribers",
      "Upload prescriptions with prescribing doctor & date metadata",
      "Submit correction requests when a medicine changed or stopped",
      "Read reviewed safety notices with clear non-diagnostic disclaimers",
    ],
  },
  {
    title: "Pharmacist",
    badge: "Intake & Reconciliation",
    icon: Pill,
    href: "/login/pharmacy",
    authedHref: "/pharmacy",
    points: [
      "Monitor incoming prescription OCR & extraction queue",
      "Verify uncertain brand, strength & combination candidates",
      "Reconcile multi-doctor lists and flag duplicate therapies",
      "Escalate unresolved or high-risk findings to clinicians",
    ],
  },
  {
    title: "Clinician",
    badge: "Final Clinical Authority",
    icon: Stethoscope,
    href: "/login/clinical",
    authedHref: "/clinical",
    points: [
      "Inspect consolidated multi-doctor views & completeness gaps",
      "Run deterministic safety assessments with eGFR & allergy context",
      "Review evidence-backed alerts, interactions & contraindications",
      "Document acknowledge, escalate, or dismiss decisions in audit trail",
    ],
  },
];

export function RolesSection({ isAuthenticated }: { isAuthenticated: boolean }) {
  return (
    <section id="roles" className="relative z-10 mx-auto max-w-7xl px-5 py-20 sm:px-8">
      <Reveal>
        <div className="max-w-3xl">
          <div className="text-xs font-semibold uppercase tracking-[0.18em] text-[#56D9E9]">
            07 · Three Connected Operational Roles
          </div>
          <h2 className="mt-3 text-3xl font-semibold tracking-tight text-[#DCEBF0] sm:text-4xl">
            Focused accountability without portal bloat.
          </h2>
          <p className="mt-3 text-sm text-[#8BA9B8] sm:text-base">
            Governance and audit remain integrated inside organization administration, while daily care flows cleanly across Patient, Pharmacist, and Clinician.
          </p>
        </div>
      </Reveal>

      <div className="mt-10 grid gap-5 lg:grid-cols-3">
        {ROLES.map((r, idx) => {
          const Icon = r.icon;
          return (
            <Reveal key={r.title} delay={idx * 0.1}>
              <div className="flex h-full flex-col justify-between rounded-2xl border border-[#123542] bg-[#0C202A]/80 p-6 backdrop-blur-xl transition-all hover:-translate-y-1 hover:border-[#17B8B0]/60">
                <div>
                  <div className="flex items-center justify-between">
                    <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-[#17B8B0]/40 bg-[#07131B] text-[#56D9E9]">
                      <Icon className="h-5 w-5" />
                    </div>
                    <span className="rounded-full border border-[#123542] bg-[#07131B] px-2.5 py-0.5 text-[11px] text-[#56D9E9]">
                      {r.badge}
                    </span>
                  </div>
                  <h3 className="mt-4 text-xl font-semibold text-[#DCEBF0]">{r.title}</h3>
                  <ul className="mt-4 space-y-2 text-xs text-[#8BA9B8]">
                    {r.points.map((pt) => (
                      <li key={pt}>• {pt}</li>
                    ))}
                  </ul>
                </div>

                <Link
                  href={isAuthenticated ? r.authedHref : r.href}
                  className="mt-6 inline-flex items-center gap-1.5 text-xs font-semibold text-[#56D9E9] hover:text-[#17B8B0]"
                >
                  Open {r.title} workspace
                  <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              </div>
            </Reveal>
          );
        })}
      </div>
    </section>
  );
}
