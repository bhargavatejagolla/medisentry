"use client";

import { useEffect } from "react";
import { AlertCircle, RefreshCw } from "lucide-react";
import { Button, Card, CardContent } from "@/components/ui";

export default function GlobalError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  useEffect(() => {
    console.error("Route error:", error);
  }, [error]);

  return (
    <Card className="border-[var(--severity-high-border)]">
      <CardContent className="flex flex-col items-center gap-3 p-10 text-center">
        <AlertCircle className="h-8 w-8 text-[var(--danger)]" />
        <h1 className="type-h2">Unexpected workspace error</h1>
        <p className="type-small max-w-md text-[var(--foreground-muted)]">
          {error.message || "An unexpected error interrupted this view."}
        </p>
        <Button variant="primary" size="sm" onClick={reset}>
          <RefreshCw className="h-3.5 w-3.5" />
          Try again
        </Button>
      </CardContent>
    </Card>
  );
}
