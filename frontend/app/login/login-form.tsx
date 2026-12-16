"use client";

import dynamic from "next/dynamic";
import { useMemo, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { motion } from "framer-motion";
import {
  Activity,
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  Database,
  Eye,
  EyeOff,
  FileCheck2,
  Layers,
  Loader2,
  Lock,
  Mail,
  Pill,
  Shield,
  ShieldCheck,
  UserPlus,
  UserRound,
} from "lucide-react";
import { createClient } from "@/lib/supabase/client";
import { recordAuthEvent } from "@/lib/audit";
import BorderGlow from "@/components/ui/border-glow";
import CursorGrid from "@/components/ui/cursor-grid";

const ClinicalIdentityChamber = dynamic(
  () => import("@/components/auth/clinical-identity-chamber").then((mod) => mod.ClinicalIdentityChamber),
  {
    ssr: false,
    loading: () => (
      <div className="flex h-[220px] w-full items-center justify-center rounded-2xl border border-[#123C46]/70 bg-[#0D2632]/40">
        <div className="h-14 w-14 animate-pulse rounded-xl border border-[#69D9F0]/40 bg-[#22C7C0]/15" />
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

  // Shared form state preserved cleanly across rapid directional switches
  const [displayName, setDisplayName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [focusedField, setFocusedField] = useState<"none" | "name" | "email" | "password">("none");
  const [typingTick, setTypingTick] = useState(0);

  const [busy, setBusy] = useState(false);
  const [authSuccess, setAuthSuccess] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  const switchMode = (nextMode: "login" | "signup") => {
    if (nextMode === mode) return;
    setMode(nextMode);
    setError("");
    setMessage("");
  };

  // Truthful local validation & strength indicators (never transmitted or logged)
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

  async function submitLogin(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const supabase = createClient();
      const { data, error: authError } = await supabase.auth.signInWithPassword({
        email: emailTrimmed,
        password,
      });
      if (authError) throw authError;
      if (data.session) await recordAuthEvent(data.session, "login");
      setAuthSuccess(true);
      const next = search.get("next");
      window.location.assign(next?.startsWith("/") ? next : "/");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed. Please try again.");
    } finally {
      setBusy(false);
    }
  }

  async function submitSignup(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const supabase = createClient();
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
    } catch (err) {
      setError(err instanceof Error ? err.message : "Registration failed. Please try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="relative flex min-h-screen items-center justify-center overflow-x-clip bg-[#06131C] px-4 py-4 text-[#E8F4F5] sm:px-6 lg:h-screen lg:overflow-hidden lg:px-10">
      <div aria-hidden="true" className="pointer-events-none fixed inset-0 z-0">
        <CursorGrid
          cellSize={60}
          color="#22C7C0"
          gridColor="#69D9F0"
          highlight="area"
          gridStyle="lines"
          radius={150}
          holdTime={360}
          fadeDuration={700}
          maxOpacity={0.48}
          fillOpacity={0.035}
          gridOpacity={0.055}
          spotlight={0.45}
          ambient={0.1}
          edgeFade={0.24}
          clickPulse
          dpr={1.5}
        />
      </div>
      <div
        aria-hidden="true"
        className="pointer-events-none fixed -left-40 -top-40 h-[520px] w-[520px] rounded-full bg-[#22C7C0]/14 blur-[150px]"
      />
      <div
        aria-hidden="true"
        className="pointer-events-none fixed -bottom-40 right-[-120px] h-[520px] w-[520px] rounded-full bg-[#A99BFF]/12 blur-[150px]"
      />

      <div className="relative z-10 grid w-full max-w-6xl items-center gap-10 lg:grid-cols-[1.08fr_0.92fr]">
        {/* Left: Seamless Clinical Identity Verification Chamber (No Box) */}
        <motion.section
          initial={{ opacity: 0, x: -16 }}
          animate={{ opacity: 1, x: 0 }}
          transition={{ duration: 0.6, ease: [0.22, 1, 0.36, 1] }}
          className="hidden flex-col justify-between space-y-3.5 lg:flex"
        >
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-full border border-[#22C7C0]/45 bg-[#0D2632]/90 shadow-[0_0_24px_rgba(34,199,192,0.28)]">
              <Activity className="h-5 w-5 text-[#69D9F0]" />
            </div>
            <div>
              <p className="font-display text-sm font-semibold tracking-[0.18em] text-[#E8F4F5]">
                MEDISENTRY
              </p>
              <p className="text-[10px] font-medium tracking-[0.18em] text-[#22C7C0]">
                CLINICAL MEDICATION INTELLIGENCE
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2 text-[11px] font-medium text-[#9BB7C6]">
            <span className="inline-flex items-center gap-1.5 rounded-full border border-[#22C7C0]/30 bg-[#0D2632]/70 px-3 py-1">
              <Pill className="h-3.5 w-3.5 text-[#69D9F0]" />
              {mode === "login" ? "Identity" : "New Account"}
            </span>
            <ArrowRight className="h-3 w-3 text-[#69D9F0]" />
            <span className="inline-flex items-center gap-1.5 rounded-full border border-[#22C7C0]/30 bg-[#0D2632]/70 px-3 py-1">
              <Layers className="h-3.5 w-3.5 text-[#22C7C0]" />
              {mode === "login" ? "Authentication" : "Identity Setup"}
            </span>
            <ArrowRight className="h-3 w-3 text-[#69D9F0]" />
            <span className="inline-flex items-center gap-1.5 rounded-full border border-[#A99BFF]/35 bg-[#0D2632]/70 px-3 py-1">
              <ShieldCheck className="h-3.5 w-3.5 text-[#A99BFF]" />
              Secure Workspace
            </span>
          </div>

          <div className="space-y-2.5">
            <h1 className="font-display text-3xl font-bold leading-[1.12] tracking-tight text-[#E8F4F5] xl:text-[2.45rem]">
              Every medication. Every change. Every risk.{" "}
              <span className="animate-gradient-x bg-gradient-to-r from-[#22C7C0] via-[#69D9F0] to-[#A99BFF] bg-[length:200%_auto] bg-clip-text text-transparent">
                Accounted for.
              </span>
            </h1>
            <p className="max-w-lg text-sm leading-relaxed text-[#9BB7C6]">
              {mode === "login"
                ? "Verify your clinical identity to access consolidated patient histories, evidence trails, and safety reviews."
                : "Create a workspace account protected by Supabase Auth and PostgreSQL Row-Level Security."}
            </p>
          </div>

          <div className="relative">
            <ClinicalIdentityChamber
              mode={mode}
              focusedField={focusedField}
              submitting={busy}
              typingTick={typingTick}
            />
          </div>

          <div className="flex flex-wrap items-center gap-2.5 text-xs text-[#9BB7C6]">
            <span className="inline-flex items-center gap-2 rounded-full border border-[#123C46] bg-[#0D2632]/65 px-3.5 py-1.5 backdrop-blur-md">
              <Layers className="h-3.5 w-3.5 text-[#69D9F0]" />
              Consolidated History
            </span>
            <span className="inline-flex items-center gap-2 rounded-full border border-[#123C46] bg-[#0D2632]/65 px-3.5 py-1.5 backdrop-blur-md">
              <AlertTriangle className="h-3.5 w-3.5 text-[#22C7C0]" />
              Safety Review
            </span>
            <span className="inline-flex items-center gap-2 rounded-full border border-[#123C46] bg-[#0D2632]/65 px-3.5 py-1.5 backdrop-blur-md">
              <ShieldCheck className="h-3.5 w-3.5 text-[#A99BFF]" />
              Evidence Trail
            </span>
          </div>
        </motion.section>

        {/* Right: Luminous Iridescent Dual-Portal Sliding Auth Card */}
        <BorderGlow
          edgeSensitivity={28}
          glowColor="184 78 65"
          backgroundColor="#071923"
          borderRadius={24}
          glowRadius={36}
          glowIntensity={0.85}
          coneSpread={26}
          animated
          colors={["#22C7C0", "#69D9F0", "#A99BFF"]}
          fillOpacity={0.35}
          className="mx-auto w-full max-w-[465px] backdrop-blur-2xl"
        >
        <section className="p-5 sm:p-6">
          <div className="mb-4 flex items-center justify-between gap-2">
            <Link
              href="/welcome"
              className="inline-flex items-center gap-1.5 rounded-full border border-[#123C46] bg-[#06131C]/75 px-3.5 py-1.5 text-xs font-medium text-[#9BB7C6] transition hover:border-[#22C7C0]/60 hover:text-[#E8F4F5]"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              Back to MediSentry
            </Link>
            <div className="flex flex-col items-end gap-1">
              <span className="font-mono text-[11px] text-[#E8F4F5]/85">
                {mode === "login" ? "01 / 02 · SIGN IN" : "02 / 02 · REGISTER"}
              </span>
              <div className="flex gap-1">
                <span
                  className={`h-1 w-5 rounded-full transition-colors ${
                    mode === "login" ? "bg-[#22C7C0]" : "bg-[#123C46]"
                  }`}
                />
                <span
                  className={`h-1 w-5 rounded-full transition-colors ${
                    mode === "signup" ? "bg-[#22C7C0]" : "bg-[#123C46]"
                  }`}
                />
              </div>
            </div>
          </div>

          {/* Sliding Pill Tab Selector */}
          <div className="mb-4 grid grid-cols-2 rounded-full border border-[#123C46] bg-[#06131C]/85 p-1" role="tablist">
            {(["login", "signup"] as const).map((tab) => {
              const active = mode === tab;
              return (
                <button
                  key={tab}
                  type="button"
                  role="tab"
                  aria-selected={active}
                  onClick={() => switchMode(tab)}
                  className={`relative flex items-center justify-center gap-1.5 rounded-full px-3 py-2 text-xs font-semibold transition-colors ${
                    active ? "text-[#06131C]" : "text-[#8BA9B8] hover:text-[#E8F4F5]"
                  }`}
                >
                  {active && (
                    <motion.span
                      layoutId="dual-portal-pill"
                      transition={{ type: "spring", stiffness: 280, damping: 28 }}
                      className="absolute inset-0 rounded-full bg-gradient-to-r from-[#22C7C0] to-[#69D9F0] shadow-[0_0_24px_rgba(34,199,192,0.38)]"
                    />
                  )}
                  <span className="relative z-10 inline-flex items-center gap-1.5">
                    {tab === "login" ? (
                      <UserRound className="h-3.5 w-3.5" />
                    ) : (
                      <UserPlus className="h-3.5 w-3.5" />
                    )}
                    {tab === "login" ? "Sign in" : "Create account"}
                  </span>
                </button>
              );
            })}
          </div>

          {/* Clipped Horizontal Track Viewport (True Left <-> Right Travel) */}
          <div className="overflow-hidden">
            <motion.div
              className="flex w-[200%]"
              animate={{ x: mode === "login" ? "0%" : "-50%" }}
              transition={{ type: "spring", stiffness: 90, damping: 22, mass: 0.9 }}
            >
              {/* PANEL 1: SIGN IN (Left on Track) */}
              <div
                className="w-1/2 shrink-0 pr-1"
                aria-hidden={mode !== "login"}
              >
                <form onSubmit={submitLogin} className="space-y-4">
                  <div className="mb-2">
                    <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[#22C7C0]">
                      {portalInfo ? portalInfo.title : "Sign in · Active"}
                    </p>
                    <h2 className="font-display mt-1 text-2xl font-semibold text-[#E8F4F5]">Welcome back.</h2>
                    <p className="mt-1 text-sm text-[#8BA9B8]">
                      {portalInfo ? portalInfo.subtitle : "Continue to your clinical intelligence workspace."}
                    </p>
                  </div>

                  {/* Email */}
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
                        tabIndex={mode === "login" ? 0 : -1}
                        type="email"
                        autoComplete="email"
                        value={email}
                        onFocus={() => setFocusedField("email")}
                        onBlur={() => setFocusedField("none")}
                        onChange={(e) => {
                          setEmail(e.target.value);
                          setTypingTick((t) => t + 1);
                        }}
                        className="h-11 w-full rounded-xl border border-[#123C46] bg-[#06131C]/90 pl-10 pr-3 text-sm text-[#E8F4F5] placeholder-[#8BA9B8]/60 outline-none transition-colors focus:border-[#22C7C0] focus:ring-2 focus:ring-[#22C7C0]/25"
                        placeholder="name@organization.com"
                      />
                      {focusedField === "email" && mode === "login" && (
                        <motion.div
                          aria-hidden="true"
                          animate={{ x: ["-100%", "100%"] }}
                          transition={{ duration: 2.0, repeat: Infinity, ease: "linear" }}
                          className="pointer-events-none absolute bottom-0 left-0 h-[2px] w-1/2 bg-gradient-to-r from-transparent via-[#69D9F0] to-transparent"
                        />
                      )}
                    </div>
                  </div>

                  {/* Password */}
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
                        tabIndex={mode === "login" ? 0 : -1}
                        minLength={8}
                        type={showPassword ? "text" : "password"}
                        autoComplete="current-password"
                        value={password}
                        onFocus={() => setFocusedField("password")}
                        onBlur={() => setFocusedField("none")}
                        onChange={(e) => {
                          setPassword(e.target.value);
                          setTypingTick((t) => t + 1);
                        }}
                        className="h-11 w-full rounded-xl border border-[#123C46] bg-[#06131C]/90 pl-10 pr-11 text-sm text-[#E8F4F5] placeholder-[#8BA9B8]/60 outline-none transition-colors focus:border-[#22C7C0] focus:ring-2 focus:ring-[#22C7C0]/25"
                        placeholder="Enter your password"
                      />
                      <button
                        type="button"
                        tabIndex={mode === "login" ? 0 : -1}
                        onClick={() => setShowPassword((v) => !v)}
                        className="absolute right-3 top-1/2 -translate-y-1/2 text-[#8BA9B8] transition-colors hover:text-[#69D9F0]"
                        aria-label={showPassword ? "Hide password" : "Show password"}
                      >
                        {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                      </button>
                    </div>
                  </div>

                  {error && mode === "login" && (
                    <p role="alert" className="rounded-xl border border-[#F16D83]/45 bg-[#F16D83]/10 px-3.5 py-2.5 text-xs text-[#F16D83]">
                      {error}
                    </p>
                  )}

                  <button
                    type="submit"
                    tabIndex={mode === "login" ? 0 : -1}
                    disabled={busy}
                    className="relative flex h-11 w-full items-center justify-center gap-2 overflow-hidden rounded-xl bg-gradient-to-r from-[#22C7C0] to-[#69D9F0] px-4 text-sm font-semibold text-[#06131C] shadow-[0_0_24px_rgba(34,199,192,0.3)] transition-all hover:opacity-95 disabled:cursor-not-allowed disabled:opacity-60"
                  >
                    {busy ? (
                      <>
                        <Loader2 className="h-4 w-4 animate-spin" />
                        Authenticating…
                      </>
                    ) : authSuccess ? (
                      <>
                        <ShieldCheck className="h-4 w-4" />
                        Verified · Entering workspace…
                      </>
                    ) : (
                      <>
                        Sign in securely
                        <ArrowRight className="h-4 w-4" />
                      </>
                    )}
                  </button>

                  <div className="pt-1 text-center text-xs text-[#8BA9B8]">
                    New to MediSentry?{" "}
                    <button
                      type="button"
                      tabIndex={mode === "login" ? 0 : -1}
                      onClick={() => switchMode("signup")}
                      className="font-semibold text-[#69D9F0] hover:underline"
                    >
                      Create an account →
                    </button>
                  </div>
                </form>
              </div>

              {/* PANEL 2: CREATE ACCOUNT (Right on Track) */}
              <div
                className="w-1/2 shrink-0 pl-1"
                aria-hidden={mode !== "signup"}
              >
                <form onSubmit={submitSignup} className="space-y-2.5">
                  <div className="mb-1">
                    <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[#A99BFF]">
                      Create account · Active
                    </p>
                    <h2 className="font-display mt-0.5 text-xl font-semibold text-[#E8F4F5]">Join MediSentry.</h2>
                    <p className="mt-0.5 text-xs text-[#8BA9B8]">Create your secure clinical workspace account.</p>
                  </div>

                  {/* Full Name */}
                  <div className="space-y-1">
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-medium text-[#E8F4F5]">Full name</span>
                      {displayName.length > 0 && (
                        <span className={`text-[11px] ${nameValid ? "text-[#22C7C0]" : "text-[#F5B94C]"}`}>
                          {nameValid ? "Identity ready" : "At least 2 characters"}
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
                        tabIndex={mode === "signup" ? 0 : -1}
                        autoComplete="name"
                        value={displayName}
                        onFocus={() => setFocusedField("name")}
                        onBlur={() => setFocusedField("none")}
                        onChange={(e) => {
                          setDisplayName(e.target.value);
                          setTypingTick((t) => t + 1);
                        }}
                        className="h-10 w-full rounded-xl border border-[#123C46] bg-[#06131C]/90 pl-10 pr-9 text-sm text-[#E8F4F5] placeholder-[#8BA9B8]/60 outline-none transition-colors focus:border-[#22C7C0] focus:ring-2 focus:ring-[#22C7C0]/25"
                        placeholder="Your full name"
                      />
                      {nameValid && (
                        <CheckCircle2 className="pointer-events-none absolute right-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#22C7C0]" />
                      )}
                    </div>
                  </div>

                  {/* Email */}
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
                        tabIndex={mode === "signup" ? 0 : -1}
                        type="email"
                        autoComplete="email"
                        value={email}
                        onFocus={() => setFocusedField("email")}
                        onBlur={() => setFocusedField("none")}
                        onChange={(e) => {
                          setEmail(e.target.value);
                          setTypingTick((t) => t + 1);
                        }}
                        className="h-11 w-full rounded-xl border border-[#123C46] bg-[#06131C]/90 pl-10 pr-3 text-sm text-[#E8F4F5] placeholder-[#8BA9B8]/60 outline-none transition-colors focus:border-[#22C7C0] focus:ring-2 focus:ring-[#22C7C0]/25"
                        placeholder="name@organization.com"
                      />
                      {focusedField === "email" && mode === "signup" && (
                        <motion.div
                          aria-hidden="true"
                          animate={{ x: ["-100%", "100%"] }}
                          transition={{ duration: 2.0, repeat: Infinity, ease: "linear" }}
                          className="pointer-events-none absolute bottom-0 left-0 h-[2px] w-1/2 bg-gradient-to-r from-transparent via-[#69D9F0] to-transparent"
                        />
                      )}
                    </div>
                  </div>

                  {/* Password + Local Strength Meter */}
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
                        tabIndex={mode === "signup" ? 0 : -1}
                        minLength={8}
                        type={showPassword ? "text" : "password"}
                        autoComplete="new-password"
                        value={password}
                        onFocus={() => setFocusedField("password")}
                        onBlur={() => setFocusedField("none")}
                        onChange={(e) => {
                          setPassword(e.target.value);
                          setTypingTick((t) => t + 1);
                        }}
                        className="h-11 w-full rounded-xl border border-[#123C46] bg-[#06131C]/90 pl-10 pr-11 text-sm text-[#E8F4F5] placeholder-[#8BA9B8]/60 outline-none transition-colors focus:border-[#22C7C0] focus:ring-2 focus:ring-[#22C7C0]/25"
                        placeholder="Create a password (min 8 chars)"
                      />
                      <button
                        type="button"
                        tabIndex={mode === "signup" ? 0 : -1}
                        onClick={() => setShowPassword((v) => !v)}
                        className="absolute right-3 top-1/2 -translate-y-1/2 text-[#8BA9B8] transition-colors hover:text-[#69D9F0]"
                        aria-label={showPassword ? "Hide password" : "Show password"}
                      >
                        {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                      </button>
                    </div>

                    <div className="space-y-1.5 rounded-xl border border-[#123C46]/80 bg-[#06131C]/80 p-2.5">
                      <div className="flex items-center justify-between text-[11px]">
                        <span className="inline-flex items-center gap-1.5 text-[#8BA9B8]">
                          <Shield className={`h-3.5 w-3.5 ${pwChecks.score >= 4 ? "text-[#22C7C0]" : "text-[#69D9F0]"}`} />
                          Password strength
                        </span>
                        <span className="text-[#69D9F0]">
                          {password.length === 0 ? "Waiting" : pwChecks.score >= 4 ? "Strong" : pwChecks.score >= 2 ? "Moderate" : "Too short"}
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
                      <div className="flex flex-wrap gap-2 text-[10px] text-[#8BA9B8]">
                        <span className={pwChecks.hasLen ? "text-[#22C7C0]" : ""}>• 8+ chars</span>
                        <span className={pwChecks.hasCase ? "text-[#22C7C0]" : ""}>• Upper &amp; lower</span>
                        <span className={pwChecks.hasNumOrSym ? "text-[#22C7C0]" : ""}>• Number / symbol</span>
                      </div>
                    </div>
                  </div>

                  {error && mode === "signup" && (
                    <p role="alert" className="rounded-xl border border-[#F16D83]/45 bg-[#F16D83]/10 px-3.5 py-2.5 text-xs text-[#F16D83]">
                      {error}
                    </p>
                  )}
                  {message && mode === "signup" && (
                    <p role="status" className="rounded-xl border border-[#22C7C0]/45 bg-[#22C7C0]/10 px-3.5 py-2.5 text-xs text-[#69D9F0]">
                      {message}
                    </p>
                  )}

                  <button
                    type="submit"
                    tabIndex={mode === "signup" ? 0 : -1}
                    disabled={busy}
                    className="relative flex h-11 w-full items-center justify-center gap-2 overflow-hidden rounded-xl bg-gradient-to-r from-[#22C7C0] to-[#69D9F0] px-4 text-sm font-semibold text-[#06131C] shadow-[0_0_24px_rgba(34,199,192,0.3)] transition-all hover:opacity-95 disabled:cursor-not-allowed disabled:opacity-60"
                  >
                    {busy ? (
                      <>
                        <Loader2 className="h-4 w-4 animate-spin" />
                        Creating account…
                      </>
                    ) : (
                      <>
                        Create account
                        <ArrowRight className="h-4 w-4" />
                      </>
                    )}
                  </button>

                  <div className="pt-1 text-center text-xs text-[#8BA9B8]">
                    Already registered?{" "}
                    <button
                      type="button"
                      tabIndex={mode === "signup" ? 0 : -1}
                      onClick={() => switchMode("login")}
                      className="font-semibold text-[#69D9F0] hover:underline"
                    >
                      Sign in →
                    </button>
                  </div>
                </form>
              </div>
            </motion.div>
          </div>

          <div className="mt-6 grid grid-cols-3 gap-2 border-t border-[#123C46]/70 pt-4 text-[11px] text-[#8BA9B8]">
            <span className="inline-flex items-center justify-center gap-1.5">
              <Lock className="h-3.5 w-3.5 text-[#22C7C0]" />
              Encrypted &amp; Secure
            </span>
            <span className="inline-flex items-center justify-center gap-1.5 border-x border-[#123C46]/70">
              <Database className="h-3.5 w-3.5 text-[#69D9F0]" />
              Role-based Access
            </span>
            <span className="inline-flex items-center justify-center gap-1.5">
              <FileCheck2 className="h-3.5 w-3.5 text-[#A99BFF]" />
              Audit Ready
            </span>
          </div>
        </section>
        </BorderGlow>
      </div>
    </main>
  );
}
