import { Suspense } from "react";
import { LoginForm } from "../login-form";

export default async function PortalLoginPage({
  params,
}: {
  params: Promise<{ portal: string }>;
}) {
  const { portal } = await params;
  return (
    <Suspense
      fallback={
        <main className="grid min-h-screen place-items-center text-sm text-[var(--foreground-muted)]">
          Loading secure sign-in…
        </main>
      }
    >
      <LoginForm portal={portal} />
    </Suspense>
  );
}
