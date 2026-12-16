"use client";

import dynamic from "next/dynamic";
import { useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { AnimatePresence, motion } from "framer-motion";
import {
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  Eye,
  EyeOff,
  Loader2,
  Lock,
  Mail,
  ShieldCheck,
  UserRound,
} from "lucide-react";
import { createClient } from "@/lib/supabase/client";
import { recordAuthEvent } from "@/lib/audit";
import { ParticleBackground } from "@/components/landing/particle-background";

const AuthGatewayScene = dynamic(
  () => import("@/components/auth/auth-gateway-scene").then((mod) => mod.AuthGatewayScene),
  {
    ssr: false,
    loading: () => (
      <div className="flex h-[240px] w-full items-center justify-center rounded-2xl border border-[#123C46]/70 bg-[#0D2632]/40">
        <div className="h-20 w-20 animate-pulse rounded-full border border-[#69D9F0]/40 bg-[#22C7C0]/15 shadow-[0_0_40px_rgba(34,199,192,0.25)]" />
      </div>
    ),
  }
);

const PORTAL_META: Record<string, { title: string; subtitle: string }> = {
  clinician: {
    title: "Clinician Workspace Sign-In",
    subtitle: "Authorized physicians and prescribers: access patient charts, prescriptions, and safety assessments.",
  },
  pharmacist: {
    title: "Pharmacist & Medication Review Sign-In",
    subtitle: "Medication reviewers: verify ambiguous identities, compare candidates, and resolve review queues.",
  },
  organization: {
    title: "Organization Administration Sign-In",
    subtitle: "Hospital administrators: manage staff memberships, roles, and organization governance.",
  },
  governance: {
    title: "Clinical Governance Sign-In",
    subtitle: "Governance reviewers: approve clinical evidence, feedback datasets, and signed ML models.",
  },
  auditor: {
    title: "Auditor Workspace Sign-In",
    subtitle: "Authorized auditors: read-only inspection of assessment provenance and audit trails.",
  },
  patient: {
    title: "Patient Portal Sign-In",
    subtitle: "Patients: view your own verified medication history, upload prescriptions, and request corrections.",
  },
};

export function LoginForm({ portal }: { portal?: string }) {
  const search = useSearchParams();
  const portalInfo = portal ? PORTAL_META[portal.toLowerCase()] : undefined;
  const [mode, setMode] = useState<"login" | "signup">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [focusedField, setFocusedField] = useState<"none" | "email" | "password">("none");
  const [busy, setBusy] = useState(false);
  const [authSuccess, setAuthSuccess] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const supabase = createClient();
      if (mode === "signup") {
        const { data, error: authError } = await supabase.auth.signUp({
          email: email.trim(),
          password,
          options: {
            data: { display_name: displayName.trim() },
            emailRedirectTo: `${window.location.origin}/auth/callback?next=/`,
          },
        });
        if (authError) throw authError;
        if (!data.session) {
          setMessage("Account created. Check your email to confirm your address, then sign in.");
        } else {
          setAuthSuccess(true);
          window.location.assign("/");
        }
      } else {
        const { data, error: authError } = await supabase.auth.signInWithPassword({
          email: email.trim(),
          password,
        });
        if (authError) throw authError;
        if (data.session) await recordAuthEvent(data.session, "login");
        setAuthSuccess(true);
        const next = search.get("next");
        window.location.assign(next?.startsWith("/") ? next : "/");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed. Please try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="relative flex min-h-screen items-center justify-center overflow-x-clip bg-[#06131C] px-4 py-8 text-[#E8F4F5] sm:px-6 lg:px-10">
      <ParticleBackground />

      <div className="relative z-10 grid w-full max-w-6xl items-center gap-8 lg:grid-cols-[1.08fr_0.92fr]">
        {/* Left Cinematic Identity */}
        <motion.section
          initial={{ opacity: 0, x: -16 }}
          animate={{ opacity: 1, x: 0 }}
          transition={{ duration: 0.6, ease: [0.22, 1, 0.36, 1] }}
          className="hidden flex-col justify-between space-y-6 rounded-3xl border border-[#123C46]/70 bg-[#0D2632]/45 p-8 backdrop-blur-xl lg:flex"
        >
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-[#22C7C0]/45 bg-[#06131C] shadow-[0_0_24px_rgba(34,199,192,0.22)]">
              <ShieldCheck className="h-5 w-5 text-[#69D9F0]" />
            </div>
            <div>
              <p className="text-sm font-semibold tracking-[0.18em] text-[#E8F4F5]">MEDISENTRY</p>
              <p className="text-[10px] font-medium tracking-[0.18em] text-[#22C7C0]">
                CLINICAL MEDICATION INTELLIGENCE
              </p>
            </div>
          </div>

          <div className="space-y-3">
            <p className="text-[11px] font-semibold uppercase tracking-[0.22em] text-[#69D9F0]">
              CLINICAL INTELLIGENCE GATEWAY
            </p>
            <h1 className="text-3xl font-semibold leading-tight tracking-tight text-[#E8F4F5] xl:text-4xl">
              Every medication. Every change. Every risk. Accounted for.
            </h1>
            <p className="max-w-lg text-sm leading-relaxed text-[#8BA9B8]">
              A clinician-led medication intelligence workspace designed to bring fragmented histories together, resolve uncertainty, and make safety evidence visible.
            </p>
          </div>

          <div className="overflow-hidden rounded-2xl border border-[#123C46] bg-[#06131C]/70 p-3">
            <AuthGatewayScene focusedField={focusedField} />
            <div className="mt-2 flex items-center justify-between border-t border-[#123C46]/70 pt-2.5 text-[11px]">
              <span className="font-semibold tracking-[0.14em] text-[#22C7C0]">MEDISENTRY INTELLIGENCE</span>
              <span className="text-[#8BA9B8]">Identity · Evidence · Review</span>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-5 text-xs text-[#8BA9B8]">
            <span className="inline-flex items-center gap-1.5">
              <ShieldCheck className="h-3.5 w-3.5 text-[#22C7C0]" />
              Secure access
            </span>
            <span className="inline-flex items-center gap-1.5">
              <CheckCircle2 className="h-3.5 w-3.5 text-[#69D9F0]" />
              Traceable evidence
            </span>
            <span className="inline-flex items-center gap-1.5">
              <Lock className="h-3.5 w-3.5 text-[#A99BFF]" />
              Human clinical review
            </span>
          </div>
        </motion.section>

        {/* Right Glass Authentication Panel */}
        <motion.section
          initial={{ opacity: 0, y: 16 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.6, delay: 0.1, ease: [0.22, 1, 0.36, 1] }}
          className="rounded-3xl border border-[#123C46] bg-[#0D2632]/80 p-6 shadow-[0_0_70px_rgba(34,199,192,0.12)] backdrop-blur-xl sm:p-9"
        >
          <div className="mb-6 flex items-center justify-between gap-2">
            <Link
              href="/welcome"
              className="inline-flex items-center gap-1.5 rounded-xl border border-[#123C46] bg-[#06131C]/80 px-3 py-1.5 text-xs font-medium text-[#8BA9B8] transition hover:border-[#22C7C0]/60 hover:text-[#E8F4F5]"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              Back to MediSentry
            </Link>
            <div className="flex items-center gap-2 lg:hidden">
              <ShieldCheck className="h-4 w-4 text-[#69D9F0]" />
              <span className="text-xs font-semibold tracking-[0.15em] text-[#E8F4F5]">MEDISENTRY</span>
            </div>
          </div>

          <div className="mb-6">
            <div className="mb-3 inline-flex h-10 w-10 items-center justify-center rounded-xl border border-[#22C7C0]/45 bg-[#06131C] text-[#69D9F0]">
              <Lock className="h-4 w-4" />
            </div>
            <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[#22C7C0]">
              {portalInfo ? portalInfo.title : "Secure Clinical Access"}
            </p>
            <AnimatePresence mode="wait">
              <motion.div
                key={mode}
                initial={{ opacity: 0, y: 6 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -6 }}
                transition={{ duration: 0.2 }}
              >
                <h2 className="mt-1.5 text-2xl font-semibold text-[#E8F4F5]">
                  {mode === "login" ? "Welcome back." : "Create your account."}
                </h2>
                <p className="mt-1.5 text-sm text-[#8BA9B8]">
                  {portalInfo
                    ? portalInfo.subtitle
                    : mode === "login"
                      ? "Your clinical intelligence workspace is ready."
                      : "Register with your work email to access MediSentry."}
                </p>
              </motion.div>
            </AnimatePresence>
          </div>

          {/* Segmented Mode Selector */}
          <div className="mb-6 grid grid-cols-2 rounded-xl border border-[#123C46] bg-[#06131C]/90 p-1">
            {(["login", "signup"] as const).map((tab) => {
              const active = mode === tab;
              return (
                <button
                  key={tab}
                  type="button"
                  onClick={() => {
                    setMode(tab);
                    setError("");
                    setMessage("");
                  }}
                  className={`relative rounded-lg px-3 py-2 text-xs font-semibold transition-colors ${
                    active ? "text-[#06131C]" : "text-[#8BA9B8] hover:text-[#E8F4F5]"
                  }`}
                >
                  {active && (
                    <motion.span
                      layoutId="auth-mode-pill"
                      transition={{ type: "spring", stiffness: 380, damping: 32 }}
                      className="absolute inset-0 rounded-lg bg-gradient-to-r from-[#22C7C0] to-[#69D9F0]"
                    />
                  )}
                  <span className="relative z-10">{tab === "login" ? "Sign in" : "Create account"}</span>
                </button>
              );
            })}
          </div>

          <form onSubmit={submit} className="space-y-4">
            <AnimatePresence initial={false}>
              {mode === "signup" && (
                <motion.label
                  initial={{ opacity: 0, height: 0 }}
                  animate={{ opacity: 1, height: "auto" }}
                  exit={{ opacity: 0, height: 0 }}
                  transition={{ duration: 0.24 }}
                  className="block space-y-1.5 overflow-hidden"
                >
                  <span className="text-xs font-medium text-[#E8F4F5]">Full name</span>
                  <div className="relative">
                    <UserRound className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-[#8BA9B8]" />
                    <input
                      required
                      autoComplete="name"
                      value={displayName}
                      onChange={(e) => setDisplayName(e.target.value)}
                      className="h-11 w-full rounded-xl border border-[#123C46] bg-[#06131C]/90 pl-10 pr-3 text-sm text-[#E8F4F5] placeholder-[#8BA9B8]/60 outline-none transition-colors focus:border-[#22C7C0] focus:ring-2 focus:ring-[#22C7C0]/25"
                      placeholder="Your full name"
                    />
                  </div>
                </motion.label>
              )}
            </AnimatePresence>

            <label className="block space-y-1.5">
              <span className="text-xs font-medium text-[#E8F4F5]">Email address</span>
              <div className="relative">
                <Mail className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-[#8BA9B8]" />
                <input
                  required
                  type="email"
                  autoComplete="email"
                  value={email}
                  onFocus={() => setFocusedField("email")}
                  onBlur={() => setFocusedField("none")}
                  onChange={(e) => setEmail(e.target.value)}
                  className="h-11 w-full rounded-xl border border-[#123C46] bg-[#06131C]/90 pl-10 pr-3 text-sm text-[#E8F4F5] placeholder-[#8BA9B8]/60 outline-none transition-colors focus:border-[#22C7C0] focus:ring-2 focus:ring-[#22C7C0]/25"
                  placeholder="name@organization.com"
                />
              </div>
            </label>

            <label className="block space-y-1.5">
              <span className="text-xs font-medium text-[#E8F4F5]">Password</span>
              <div className="relative">
                <Lock className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-[#8BA9B8]" />
                <input
                  required
                  minLength={8}
                  type={showPassword ? "text" : "password"}
                  autoComplete={mode === "login" ? "current-password" : "new-password"}
                  value={password}
                  onFocus={() => setFocusedField("password")}
                  onBlur={() => setFocusedField("none")}
                  onChange={(e) => setPassword(e.target.value)}
                  className="h-11 w-full rounded-xl border border-[#123C46] bg-[#06131C]/90 pl-10 pr-11 text-sm text-[#E8F4F5] placeholder-[#8BA9B8]/60 outline-none transition-colors focus:border-[#22C7C0] focus:ring-2 focus:ring-[#22C7C0]/25"
                  placeholder="At least 8 characters"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((v) => !v)}
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-[#8BA9B8] transition-colors hover:text-[#69D9F0]"
                  aria-label={showPassword ? "Hide password" : "Show password"}
                >
                  {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </div>
              {mode === "signup" && (
                <p className="text-[11px] text-[#8BA9B8]">Minimum 8 characters required for Supabase account security.</p>
              )}
            </label>

            {error && (
              <p role="alert" className="rounded-xl border border-[#F16D83]/45 bg-[#F16D83]/10 px-3.5 py-2.5 text-xs text-[#F16D83]">
                {error}
              </p>
            )}
            {message && (
              <p role="status" className="rounded-xl border border-[#22C7C0]/45 bg-[#22C7C0]/10 px-3.5 py-2.5 text-xs text-[#69D9F0]">
                {message}
              </p>
            )}

            <button
              disabled={busy}
              className="flex h-11 w-full items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-[#22C7C0] to-[#69D9F0] px-4 text-sm font-semibold text-[#06131C] shadow-[0_0_24px_rgba(34,199,192,0.3)] transition-all hover:opacity-95 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {busy ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Authenticating…
                </>
              ) : authSuccess ? (
                <>
                  <CheckCircle2 className="h-4 w-4" />
                  Redirecting to workspace…
                </>
              ) : (
                <>
                  {mode === "login" ? "Sign in securely" : "Create account"}
                  <ArrowRight className="h-4 w-4" />
                </>
              )}
            </button>
          </form>

          <p className="mt-6 text-center text-[11px] leading-5 text-[#8BA9B8]">
            Protected by Supabase Auth &amp; PostgreSQL Row-Level Security. Clinical decisions remain the responsibility of qualified clinicians.
          </p>
        </motion.section>
      </div>
    </main>
  );
}
