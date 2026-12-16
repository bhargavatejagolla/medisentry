"use client";

import Link from "next/link";
import { ArrowRight, Pill, Stethoscope, Users } from "lucide-react";
import { Reveal } from "./motion-primitives";

const ROLES = [
  {
    title: "Patient",
    badge: "Extended Product Capability",
    accent: "border-[#69D9F0]/40 bg-[#0D2632]/75",
    icon: Users,
    href: "/login/patient",
    authedHref: "/portal",
    points: [
      "View own consolidated medication history",
      "Upload prescriptions with prescribing doctor & date",
      "Submit correction requests when medicines change",
      "Read reviewed safety notices with clear disclaimers",
    ],
  },
  {
    title: "Pharmacist",
    badge: "Identity & Reconciliation",
    accent: "border-[#A99BFF]/40 bg-[#0B1C2C]/80",
    icon: Pill,
    href: "/login/pharmacy",
    authedHref: "/pharmacy",
    points: [
      "Process incoming OCR & extraction queue",
      "Verify brand, strength & combination candidates",
      "Reconcile multi-doctor lists & flag duplicates",
      "Escalate unresolved risks to clinicians",
    ],
  },
  {
    title: "Clinician",
    badge: "Final Clinical Authority",
    accent: "border-[#22C7C0]/55 bg-[#0D2A33]/85",
    icon: Stethoscope,
    href: "/login/clinical",
    authedHref: "/clinical",
    points: [
      "Inspect consolidated view & missing-context gaps",
      "Run deterministic safety assessments",
      "Review evidence-backed alerts & limitations",
      "Document final decisions in append-only audit trail",
    ],
  },
];

export function RolesSection({ isAuthenticated }: { isAuthenticated: boolean }) {
  return (
    <section id="roles" className="relative z-10 border-t border-[#123C46]/50 bg-[#06131C]/90 py-20">
      <div className="mx-auto max-w-7xl px-5 sm:px-8">
        <Reveal>
          <div className="max-w-3xl">
            <div className="text-xs font-semibold uppercase tracking-[0.18em] text-[#69D9F0]">
              07 · Three Connected Operational Roles
            </div>
            <h2 className="mt-3 text-3xl font-semibold tracking-tight text-[#E8F4F5] sm:text-4xl">
              Clear separation between identity verification and clinical authority.
            </h2>
            <p className="mt-3 text-sm text-[#8BA9B8] sm:text-base">
              Pharmacists verify medication identities and reconcile drafts; clinicians hold final authority on clinical safety decisions. Governance and audit remain inside organization administration.
            </p>
          </div>
        </Reveal>

        <div className="mt-10 grid gap-5 lg:grid-cols-3">
          {ROLES.map((r, idx) => {
            const Icon = r.icon;
            return (
              <Reveal key={r.title} delay={idx * 0.1}>
                <div className={`flex h-full flex-col justify-between rounded-2xl border p-6 backdrop-blur-xl transition-all hover:-translate-y-1 ${r.accent}`}>
                  <div>
                    <div className="flex items-center justify-between">
                      <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-[#22C7C0]/45 bg-[#06131C] text-[#69D9F0]">
                        <Icon className="h-5 w-5" />
                      </div>
                      <span className="rounded-full border border-[#123C46] bg-[#06131C] px-2.5 py-0.5 text-[11px] text-[#69D9F0]">
                        {r.badge}
                      </span>
                    </div>
                    <h3 className="mt-4 text-xl font-semibold text-[#E8F4F5]">{r.title}</h3>
                    <ul className="mt-4 space-y-2 text-xs text-[#8BA9B8]">
                      {r.points.map((pt) => (
                        <li key={pt}>• {pt}</li>
                      ))}
                    </ul>
                  </div>

                  <Link
                    href={isAuthenticated ? r.authedHref : r.href}
                    className="mt-6 inline-flex items-center gap-1.5 text-xs font-semibold text-[#69D9F0] hover:text-[#22C7C0]"
                  >
                    Open {r.title} workspace
                    <ArrowRight className="h-3.5 w-3.5" />
                  </Link>
                </div>
              </Reveal>
            );
          })}
        </div>
      </div>
    </section>
  );
}
