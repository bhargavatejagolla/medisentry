"use client";

import Link from "next/link";
import { AlertCircle, FileQuestion, Lock, RefreshCw, WifiOff } from "lucide-react";
import { ApiError } from "@/lib/api";
import { Button, Card, CardContent } from "@/components/ui";

export function ErrorPanel({
  error,
  title,
  onRetry,
  backHref,
  backLabel = "Back to overview",
}: {
  error: unknown;
  title?: string;
  onRetry?: () => void;
  backHref?: string;
  backLabel?: string;
}) {
  const apiErr = error instanceof ApiError ? error : null;
  const isNotFound = apiErr?.isNotFound ?? false;
  const isUnauthorized = apiErr?.isUnauthorized ?? false;
  const isNetwork = apiErr?.isNetworkError ?? false;

  const heading =
    title ??
    (isNotFound
      ? "Record not found"
      : isUnauthorized
        ? "Access denied"
        : isNetwork
          ? "Backend unavailable"
          : "Something went wrong");

  const message =
    apiErr?.detail ??
    (error instanceof Error ? error.message : "An unexpected error occurred.");

  const Icon = isNotFound
    ? FileQuestion
    : isUnauthorized
      ? Lock
      : isNetwork
        ? WifiOff
        : AlertCircle;

  return (
    <Card className="border-[var(--severity-high-border)]">
      <CardContent className="flex flex-col items-center gap-3 p-10 text-center">
        <Icon className="h-8 w-8 text-[var(--danger)]" />
        <div className="type-h3">{heading}</div>
        <p className="type-small max-w-md text-[var(--foreground-muted)]">
          {message}
        </p>
        {isUnauthorized && (
          <p className="text-xs text-[var(--foreground-subtle)]">
            Access requires an active organization membership and patient-level authorization.
          </p>
        )}
        <div className="mt-1 flex flex-wrap justify-center gap-2.5">
          {onRetry && !isNotFound && (
            <Button variant="secondary" size="sm" onClick={onRetry}>
              <RefreshCw className="h-3.5 w-3.5" />
              Retry
            </Button>
          )}
          {backHref && (
            <Button asChild variant="primary" size="sm">
              <Link href={backHref}>{backLabel}</Link>
            </Button>
          )}
        </div>
      </CardContent>
    </Card>
  );
}
