"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { motion } from "framer-motion";
import { ArrowRight, ShieldCheck, Sparkles } from "lucide-react";

const HeroScene = dynamic(
  () => import("./hero-scene").then((mod) => mod.HeroScene),
  {
    ssr: false,
    loading: () => (
      <div className="flex h-[380px] w-full items-center justify-center rounded-2xl border border-[#123542] bg-[#0C202A]/60 sm:h-[450px]">
        <div className="h-28 w-28 animate-pulse rounded-full border border-[#56D9E9]/40 bg-[#17B8B0]/15 shadow-[0_0_50px_rgba(23,184,176,0.25)]" />
      </div>
    ),
  }
);

export function HeroSection({
  isAuthenticated,
  scrollProgress,
}: {
  isAuthenticated: boolean;
  scrollProgress: number;
}) {
  return (
    <section className="relative z-10 mx-auto max-w-7xl px-5 pb-20 pt-14 sm:px-8 lg:pt-20">
      <div className="grid items-center gap-12 lg:grid-cols-[1.08fr_0.92fr]">
        <div>
          <motion.div
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.5, delay: 0.15 }}
            className="inline-flex items-center gap-2 rounded-full border border-[#17B8B0]/40 bg-[#0C202A]/90 px-3.5 py-1.5 text-[11px] font-semibold tracking-[0.18em] text-[#56D9E9]"
          >
            <Sparkles className="h-3.5 w-3.5 text-[#17B8B0]" />
            CLINICAL MEDICATION INTELLIGENCE PLATFORM
          </motion.div>

          <motion.h1
            initial={{ opacity: 0, y: 18 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.65, delay: 0.35, ease: [0.22, 1, 0.36, 1] }}
            className="mt-6 text-4xl font-semibold leading-[1.08] tracking-tight text-[#DCEBF0] sm:text-5xl lg:text-[3.5rem]"
          >
            One patient.
            <br />
            <span className="bg-gradient-to-r from-[#56D9E9] via-[#17B8B0] to-[#DCEBF0] bg-clip-text text-transparent">
              One consolidated view.
            </span>
            <br />
            Better-informed decisions.
          </motion.h1>

          <motion.p
            initial={{ opacity: 0, y: 14 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.6, delay: 0.55 }}
            className="mt-6 max-w-xl text-base leading-relaxed text-[#8BA9B8] sm:text-lg"
          >
            MediSentry brings fragmented medication histories together across prescribers, resolves messy brand and combination identities, and surfaces evidence-backed safety risks for clinician review.
          </motion.p>

          <motion.div
            initial={{ opacity: 0, y: 14 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.6, delay: 0.75 }}
            className="mt-8 flex flex-wrap items-center gap-3.5"
          >
            <a
              href="#preview"
              className="inline-flex items-center gap-2 rounded-xl bg-[#17B8B0] px-5 py-3 text-sm font-semibold text-[#07131B] shadow-[0_0_28px_rgba(23,184,176,0.38)] transition-all hover:-translate-y-0.5 hover:bg-[#56D9E9]"
            >
              Explore the platform
              <ArrowRight className="h-4 w-4" />
            </a>
            <Link
              href={isAuthenticated ? "/clinical" : "/login"}
              className="inline-flex items-center gap-2 rounded-xl border border-[#123542] bg-[#0C202A]/85 px-5 py-3 text-sm font-medium text-[#DCEBF0] backdrop-blur-md transition-all hover:-translate-y-0.5 hover:border-[#17B8B0]/60"
            >
              {isAuthenticated ? "Enter clinical workspace" : "Sign in to workspace"}
            </Link>
          </motion.div>

          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            transition={{ duration: 0.6, delay: 0.95 }}
            className="mt-6 flex items-center gap-2 text-xs text-[#8BA9B8]"
          >
            <ShieldCheck className="h-4 w-4 text-[#17B8B0]" />
            <span>Decision support only · Clinician remains in control · Never claims an incomplete list is safe</span>
          </motion.div>
        </div>

        <motion.div
          initial={{ opacity: 0, scale: 0.96 }}
          animate={{ opacity: 1, scale: 1 }}
          transition={{ duration: 0.85, delay: 0.45, ease: [0.22, 1, 0.36, 1] }}
          className="rounded-3xl border border-[#123542] bg-[#0C202A]/55 p-3 shadow-[0_0_80px_rgba(23,184,176,0.12)] backdrop-blur-xl"
        >
          <HeroScene scrollProgress={scrollProgress} />
        </motion.div>
      </div>
    </section>
  );
}
