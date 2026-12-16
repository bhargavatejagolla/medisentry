"use client";

import dynamic from "next/dynamic";
import { useMemo, useState } from "react";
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
  Shield,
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
      <div className="flex h-[220px] w-full items-center justify-center rounded-2xl border border-[#123C46]/70 bg-[#0D2632]/40">
        <div className="h-16 w-16 animate-pulse rounded-xl border border-[#69D9F0]/40 bg-[#22C7C0]/15" />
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

const FORM_VARIANTS = {
  enter: (direction: number) => ({
    x: direction > 0 ? -42 : 42,
    opacity: 0,
  }),
  center: {
    x: 0,
    opacity: 1,
  },
  exit: (direction: number) => ({
    x: direction > 0 ? 42 : -42,
    opacity: 0,
  }),
};

export function LoginForm({ portal }: { portal?: string }) {
  const search = useSearchParams();
  const portalInfo = portal ? PORTAL_META[portal.toLowerCase()] : undefined;
  const [mode, setMode] = useState<"login" | "signup">("login");
  const [direction, setDirection] = useState<number>(-1);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [focusedField, setFocusedField] = useState<"none" | "name" | "email" | "password">("none");
  const [busy, setBusy] = useState(false);
  const [authSuccess, setAuthSuccess] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  const switchMode = (nextMode: "login" | "signup") => {
    if (nextMode === mode) return;
    setDirection(nextMode === "signup" ? 1 : -1);
    setMode(nextMode);
    setError("");
    setMessage("");
  };

  // Purely local validation & password strength indicators (never logged or sent to 3D)
  const nameValid = displayName.trim().length >= 2;
  const emailTrimmed = email.trim();
  const emailValid = emailTrimmed.length > 0 && /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(emailTrimmed);

  const pwChecks = useMemo(() => {
    const hasLen = password.length >= 8;
    const hasCase = /[a-z]/.test(password) && /[A-Z]/.test(password);
    const hasNumOrSym = /[0-9!@#$%^&*()_+\-=[\]{};':"\\|,.<>/?]/.test(password);
    const hasExtraLen = password.length >= 12;
    const score = (password.length > 0 ? 1 : 0) + (hasLen ? 1 : 0) + (hasCase ? 1 : 0) + (hasNumOrSym ? 1 : 0) + (hasExtraLen ? 1 : 0);
    return { hasLen, hasCase, hasNumOrSym, score };
  }, [password]);

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const supabase = createClient();
      if (mode === "signup") {
        const { data, error: authError } = await supabase.auth.signUp({
          email: emailTrimmed,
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
          email: emailTrimmed,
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

      <div className="relative z-10 grid w-full max-w-6xl items-center gap-8 lg:grid-cols-[1.06fr_0.94fr]">
        {/* Left: MediSentry Identity Flow Environment */}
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
                THE IDENTITY INTERFACE
              </p>
            </div>
          </div>

          <div className="space-y-3">
            <p className="text-[11px] font-semibold uppercase tracking-[0.22em] text-[#69D9F0]">
              {mode === "login" ? "IDENTITY CONVERGENCE · SIGN IN" : "IDENTITY FORMATION · JOIN"}
            </p>
            <h1 className="text-3xl font-semibold leading-tight tracking-tight text-[#E8F4F5] xl:text-4xl">
              Every medication. Every change. Every risk. Accounted for.
            </h1>
            <p className="max-w-lg text-sm leading-relaxed text-[#8BA9B8]">
              {mode === "login"
                ? "Verify your clinical identity to access consolidated patient histories, evidence trails, and safety reviews."
                : "Create a workspace account protected by Supabase Auth and PostgreSQL Row-Level Security."}
            </p>
          </div>

          <div className="overflow-hidden rounded-2xl border border-[#123C46] bg-[#06131C]/75 p-3">
            <AuthGatewayScene mode={mode} focusedField={focusedField} />
            <div className="mt-2 flex items-center justify-between border-t border-[#123C46]/70 pt-2.5 text-[11px]">
              <span className="font-semibold tracking-[0.14em] text-[#22C7C0]">
                {mode === "login" ? "IDENTITY FLOW · CONVERGING" : "IDENTITY FLOW · EXPANDING"}
              </span>
              <span className="text-[#8BA9B8]">Secure Access · RLS Bound</span>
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

        {/* Right: Directional Glass Authentication Panel */}
        <motion.section
          animate={{ x: mode === "signup" ? 8 : -8 }}
          transition={{ type: "spring", stiffness: 260, damping: 28 }}
          className="overflow-hidden rounded-3xl border border-[#123C46] bg-[#0D2632]/85 p-6 shadow-[0_0_70px_rgba(34,199,192,0.12)] backdrop-blur-xl sm:p-9"
        >
          <div className="mb-5 flex items-center justify-between gap-2">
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

          {/* Segmented Selector */}
          <div className="mb-6 grid grid-cols-2 rounded-xl border border-[#123C46] bg-[#06131C]/90 p-1">
            {(["login", "signup"] as const).map((tab) => {
              const active = mode === tab;
              return (
                <button
                  key={tab}
                  type="button"
                  onClick={() => switchMode(tab)}
                  className={`relative rounded-lg px-3 py-2 text-xs font-semibold transition-colors ${
                    active ? "text-[#06131C]" : "text-[#8BA9B8] hover:text-[#E8F4F5]"
                  }`}
                >
                  {active && (
                    <motion.span
                      layoutId="identity-mode-pill"
                      transition={{ type: "spring", stiffness: 360, damping: 30 }}
                      className="absolute inset-0 rounded-lg bg-gradient-to-r from-[#22C7C0] to-[#69D9F0]"
                    />
                  )}
                  <span className="relative z-10">{tab === "login" ? "Sign in" : "Create account"}</span>
                </button>
              );
            })}
          </div>

          <AnimatePresence mode="wait" custom={direction}>
            <motion.form
              key={mode}
              custom={direction}
              variants={FORM_VARIANTS}
              initial="enter"
              animate="center"
              exit="exit"
              transition={{ duration: 0.3, ease: [0.22, 1, 0.36, 1] }}
              onSubmit={submit}
              className="space-y-4"
            >
              <div className="mb-2">
                <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[#22C7C0]">
                  {portalInfo ? portalInfo.title : mode === "login" ? "Sign in" : "Create account"}
                </p>
                <h2 className="mt-1 text-2xl font-semibold text-[#E8F4F5]">
                  {mode === "login" ? "Welcome back." : "Join MediSentry."}
                </h2>
                <p className="mt-1 text-sm text-[#8BA9B8]">
                  {portalInfo
                    ? portalInfo.subtitle
                    : mode === "login"
                      ? "Continue to your clinical intelligence workspace."
                      : "Create your clinical workspace account."}
                </p>
              </div>

              {mode === "signup" && (
                <div className="space-y-1.5">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-medium text-[#E8F4F5]">Full name</span>
                    {displayName.length > 0 && (
                      <span className={`text-[11px] ${nameValid ? "text-[#22C7C0]" : "text-[#F5B94C]"}`}>
                        {nameValid ? "Identity ready" : "Enter at least 2 characters"}
                      </span>
                    )}
                  </div>
                  <div className="relative">
                    <UserRound
                      className={`pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 transition-colors ${
                        focusedField === "name" || nameValid ? "text-[#69D9F0]" : "text-[#8BA9B8]"
                      }`}
                    />
                    <input
                      required
                      autoComplete="name"
                      value={displayName}
                      onFocus={() => setFocusedField("name")}
                      onBlur={() => setFocusedField("none")}
                      onChange={(e) => setDisplayName(e.target.value)}
                      className="h-11 w-full rounded-xl border border-[#123C46] bg-[#06131C]/90 pl-10 pr-9 text-sm text-[#E8F4F5] placeholder-[#8BA9B8]/60 outline-none transition-colors focus:border-[#22C7C0] focus:ring-2 focus:ring-[#22C7C0]/25"
                      placeholder="Your full name"
                    />
                    {nameValid && (
                      <CheckCircle2 className="pointer-events-none absolute right-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#22C7C0]" />
                    )}
                  </div>
                  <div className="h-0.5 w-full overflow-hidden rounded-full bg-[#123C46]/70">
                    <motion.div
                      className="h-full bg-gradient-to-r from-[#22C7C0] to-[#69D9F0]"
                      animate={{ width: `${Math.min(100, displayName.trim().length * 14)}%` }}
                      transition={{ duration: 0.2 }}
                    />
                  </div>
                </div>
              )}

              {/* Email with Identity Signal trace */}
              <div className="space-y-1.5">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-medium text-[#E8F4F5]">Email address</span>
                  {emailTrimmed.length > 0 && (
                    <span className={`text-[11px] ${emailValid ? "text-[#22C7C0]" : "text-[#F5B94C]"}`}>
                      {emailValid ? "Valid email format" : "Enter a valid email"}
                    </span>
                  )}
                </div>
                <div className="relative overflow-hidden rounded-xl">
                  <Mail
                    className={`pointer-events-none absolute left-3.5 top-1/2 z-10 h-4 w-4 -translate-y-1/2 transition-colors ${
                      focusedField === "email" || emailValid ? "text-[#69D9F0]" : "text-[#8BA9B8]"
                    }`}
                  />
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
                  {focusedField === "email" && (
                    <motion.div
                      aria-hidden="true"
                      animate={{ x: ["-100%", "100%"] }}
                      transition={{ duration: 2.2, repeat: Infinity, ease: "linear" }}
                      className="pointer-events-none absolute bottom-0 left-0 h-[2px] w-1/2 bg-gradient-to-r from-transparent via-[#69D9F0] to-transparent"
                    />
                  )}
                </div>
              </div>

              {/* Password with Local Security Profile */}
              <div className="space-y-1.5">
                <span className="block text-xs font-medium text-[#E8F4F5]">Password</span>
                <div className="relative">
                  <Lock
                    className={`pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 transition-colors ${
                      focusedField === "password" ? "text-[#69D9F0]" : "text-[#8BA9B8]"
                    }`}
                  />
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

                {(mode === "signup" || password.length > 0) && (
                  <div className="space-y-2 rounded-xl border border-[#123C46]/80 bg-[#06131C]/80 p-3">
                    <div className="flex items-center justify-between text-[11px]">
                      <span className="inline-flex items-center gap-1.5 font-medium text-[#8BA9B8]">
                        <Shield className={`h-3.5 w-3.5 ${pwChecks.score >= 4 ? "text-[#22C7C0]" : "text-[#69D9F0]"}`} />
                        Local security check
                      </span>
                      <span className="text-[#69D9F0]">
                        {pwChecks.score >= 4 ? "Strong" : pwChecks.score >= 2 ? "Moderate" : "Needs 8+ chars"}
                      </span>
                    </div>
                    <div className="grid grid-cols-5 gap-1.5">
                      {[1, 2, 3, 4, 5].map((idx) => (
                        <div
                          key={idx}
                          className={`h-1 rounded-full transition-colors ${
                            pwChecks.score >= idx
                              ? pwChecks.score >= 4
                                ? "bg-[#22C7C0]"
                                : "bg-[#69D9F0]"
                              : "bg-[#123C46]"
                          }`}
                        />
                      ))}
                    </div>
                    {mode === "signup" && (
                      <div className="flex flex-wrap gap-2 text-[10px] text-[#8BA9B8]">
                        <span className={pwChecks.hasLen ? "text-[#22C7C0]" : ""}>• 8+ characters</span>
                        <span className={pwChecks.hasCase ? "text-[#22C7C0]" : ""}>• Upper &amp; lowercase</span>
                        <span className={pwChecks.hasNumOrSym ? "text-[#22C7C0]" : ""}>• Number or symbol</span>
                      </div>
                    )}
                  </div>
                )}
              </div>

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
                className="relative flex h-11 w-full items-center justify-center gap-2 overflow-hidden rounded-xl bg-gradient-to-r from-[#22C7C0] to-[#69D9F0] px-4 text-sm font-semibold text-[#06131C] shadow-[0_0_24px_rgba(34,199,192,0.3)] transition-all hover:opacity-95 disabled:cursor-not-allowed disabled:opacity-60"
              >
                {busy && (
                  <motion.span
                    aria-hidden="true"
                    animate={{ x: ["-100%", "200%"] }}
                    transition={{ duration: 1.2, repeat: Infinity, ease: "linear" }}
                    className="pointer-events-none absolute inset-y-0 left-0 w-1/3 bg-gradient-to-r from-transparent via-white/35 to-transparent"
                  />
                )}
                {busy ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    Authenticating…
                  </>
                ) : authSuccess ? (
                  <>
                    <ShieldCheck className="h-4 w-4" />
                    Verified · Opening workspace…
                  </>
                ) : (
                  <>
                    {mode === "login" ? "Sign in securely" : "Create account"}
                    <ArrowRight className="h-4 w-4" />
                  </>
                )}
              </button>
            </motion.form>
          </AnimatePresence>

          <p className="mt-6 text-center text-[11px] leading-5 text-[#8BA9B8]">
            Protected by Supabase Auth &amp; PostgreSQL Row-Level Security. Clinical decisions remain the responsibility of qualified clinicians.
          </p>
        </motion.section>
      </div>
    </main>
  );
}
