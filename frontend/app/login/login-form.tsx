"use client";

import { useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Activity, ArrowLeft, ArrowRight, Eye, EyeOff, ShieldCheck } from "lucide-react";
import { createClient } from "@/lib/supabase/client";
import { recordAuthEvent } from "@/lib/audit";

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
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true); setError(""); setMessage("");
    try {
      const supabase = createClient();
      if (mode === "signup") {
        const { data, error: authError } = await supabase.auth.signUp({
          email: email.trim(), password,
          options: {
            data: { display_name: displayName.trim() },
            emailRedirectTo: `${window.location.origin}/auth/callback?next=/`,
          },
        });
        if (authError) throw authError;
        if (!data.session) {
          setMessage("Account created. Check your email to confirm your address, then sign in.");
        } else {
          window.location.assign("/");
        }
      } else {
        const { data, error: authError } = await supabase.auth.signInWithPassword({ email: email.trim(), password });
        if (authError) throw authError;
        if (data.session) await recordAuthEvent(data.session, "login");
        const next = search.get("next");
        window.location.assign(next?.startsWith("/") ? next : "/");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed. Please try again.");
    } finally { setBusy(false); }
  }

  return (
    <main className="flex min-h-screen items-center justify-center bg-[var(--background)] px-4 py-10 text-[var(--foreground)]">
      <div className="grid w-full max-w-5xl overflow-hidden rounded-2xl border border-[var(--border)] bg-[var(--surface)] shadow-[var(--shadow-lg)] md:grid-cols-[1.05fr_0.95fr]">
        <section className="relative hidden flex-col justify-between overflow-hidden bg-[var(--surface-sunken)] p-10 md:flex">
          <div className="absolute -right-24 -top-24 h-80 w-80 rounded-full bg-[var(--primary)]/10 blur-3xl" />
          <div className="relative flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-[var(--primary)] text-white"><Activity className="h-5 w-5" /></div>
            <div><p className="text-sm font-semibold">MediSentry</p><p className="text-[11px] text-[var(--foreground-muted)]">Clinical Medication Safety Intelligence</p></div>
          </div>
          <div className="relative max-w-md space-y-5">
            <p className="text-xs font-semibold uppercase tracking-[0.2em] text-[var(--primary)]">Clinical confidence starts with clarity</p>
            <h1 className="text-4xl font-semibold leading-tight tracking-tight">Every medication. Every change. Every risk. Accounted for.</h1>
            <p className="text-sm leading-6 text-[var(--foreground-muted)]">A clinician-led medication safety workspace designed to make risks visible, evidence traceable and review decisions accountable.</p>
          </div>
          <div className="relative flex items-center gap-2 text-xs text-[var(--foreground-muted)]"><ShieldCheck className="h-4 w-4 text-[var(--primary)]" /> Secure access · Human clinical review</div>
        </section>

        <section className="p-7 sm:p-10">
          <div className="mb-5 flex items-center justify-between">
            <Link
              href="/welcome"
              className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border)] bg-[var(--surface-sunken)] px-3 py-1.5 text-xs font-medium text-[var(--foreground-muted)] transition hover:border-[var(--primary)]/40 hover:text-[var(--foreground)]"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              Back to MediSentry
            </Link>
            <span className="text-[11px] text-[var(--foreground-subtle)] md:hidden">MediSentry</span>
          </div>
          <div className="mb-7">
            <p className="text-xs font-semibold uppercase tracking-[0.16em] text-[var(--primary)]">
              {portalInfo ? portalInfo.title : "Secure workspace"}
            </p>
            <h2 className="mt-2 text-2xl font-semibold">{mode === "login" ? "Welcome back" : "Create your account"}</h2>
            <p className="mt-2 text-sm text-[var(--foreground-muted)]">
              {portalInfo
                ? portalInfo.subtitle
                : mode === "login"
                  ? "Sign in to continue to your clinical workspace."
                  : "Register with your work email to get started."}
            </p>
          </div>
          <div className="mb-6 grid grid-cols-2 rounded-lg bg-[var(--surface-sunken)] p-1">
            <button type="button" onClick={() => { setMode("login"); setError(""); setMessage(""); }} className={`rounded-md px-3 py-2 text-sm font-medium ${mode === "login" ? "bg-[var(--surface)] shadow-sm" : "text-[var(--foreground-muted)]"}`}>Sign in</button>
            <button type="button" onClick={() => { setMode("signup"); setError(""); setMessage(""); }} className={`rounded-md px-3 py-2 text-sm font-medium ${mode === "signup" ? "bg-[var(--surface)] shadow-sm" : "text-[var(--foreground-muted)]"}`}>Create account</button>
          </div>
          <form onSubmit={submit} className="space-y-4">
            {mode === "signup" && <label className="block space-y-1.5"><span className="text-xs font-medium">Full name</span><input required autoComplete="name" value={displayName} onChange={e => setDisplayName(e.target.value)} className="h-11 w-full rounded-lg border border-[var(--border)] bg-[var(--background)] px-3 text-sm outline-none focus:border-[var(--primary)]" placeholder="Your name" /></label>}
            <label className="block space-y-1.5"><span className="text-xs font-medium">Email address</span><input required type="email" autoComplete="email" value={email} onChange={e => setEmail(e.target.value)} className="h-11 w-full rounded-lg border border-[var(--border)] bg-[var(--background)] px-3 text-sm outline-none focus:border-[var(--primary)]" placeholder="name@organization.com" /></label>
            <label className="block space-y-1.5"><span className="text-xs font-medium">Password</span><span className="relative block"><input required minLength={8} type={showPassword ? "text" : "password"} autoComplete={mode === "login" ? "current-password" : "new-password"} value={password} onChange={e => setPassword(e.target.value)} className="h-11 w-full rounded-lg border border-[var(--border)] bg-[var(--background)] px-3 pr-11 text-sm outline-none focus:border-[var(--primary)]" placeholder="At least 8 characters" /><button type="button" onClick={() => setShowPassword(v => !v)} className="absolute right-3 top-1/2 -translate-y-1/2 text-[var(--foreground-muted)]" aria-label={showPassword ? "Hide password" : "Show password"}>{showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}</button></span></label>
            {error && <p role="alert" className="rounded-lg border border-red-500/30 bg-red-500/5 px-3 py-2 text-xs text-red-500">{error}</p>}
            {message && <p role="status" className="rounded-lg border border-[var(--primary)]/30 bg-[var(--primary)]/5 px-3 py-2 text-xs">{message}</p>}
            <button disabled={busy} className="flex h-11 w-full items-center justify-center gap-2 rounded-lg bg-[var(--primary)] px-4 text-sm font-semibold text-white transition-opacity hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-60">{busy ? "Please wait…" : mode === "login" ? "Sign in securely" : "Create account"}<ArrowRight className="h-4 w-4" /></button>
          </form>
          <p className="mt-6 text-center text-[11px] leading-5 text-[var(--foreground-subtle)]">Access is protected by Supabase Auth. Clinical decisions remain the responsibility of qualified clinicians.</p>
        </section>
      </div>
    </main>
  );
}
