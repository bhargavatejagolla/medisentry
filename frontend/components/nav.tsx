"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const links = [
  { href: "/", label: "Dashboard" },
  { href: "/patients", label: "Patients" },
  { href: "/intelligence", label: "Intelligence" },
];

export function Nav() {
  const path = usePathname();
  return (
    <header className="border-b border-[var(--color-border)] bg-[var(--color-panel)]">
      <div className="mx-auto flex max-w-7xl items-center gap-6 px-6 py-3">
        <Link href="/" className="text-lg font-semibold">
          MediSentry
        </Link>
        <nav className="flex gap-4 text-sm">
          {links.map((l) => {
            const active = path === l.href;
            return (
              <Link
                key={l.href}
                href={l.href}
                className={
                  active
                    ? "text-[var(--color-text)] font-medium"
                    : "text-[var(--color-muted)] hover:text-[var(--color-text)]"
                }
              >
                {l.label}
              </Link>
            );
          })}
        </nav>
        <div className="ml-auto text-xs text-[var(--color-muted)]">
          Decision support only · clinician decides
        </div>
      </div>
    </header>
  );
}
