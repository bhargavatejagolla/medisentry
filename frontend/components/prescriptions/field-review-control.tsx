"use client";

import { useState } from "react";
import { Crosshair } from "lucide-react";
import { Badge, Button, Input } from "@/components/ui";

export function FieldReviewControl({
  fieldName,
  label,
  extractedValue,
  finalValue,
  reviewState,
  extractionStatus,
  disabled,
  onFocusSource,
  onSubmit,
}: {
  fieldName: string;
  label: string;
  extractedValue?: string | null;
  finalValue?: string | null;
  reviewState: string;
  extractionStatus?: string;
  disabled?: boolean;
  onFocusSource: () => void;
  onSubmit: (payload: { state: string; value?: string | null; reason?: string | null }) => void;
}) {
  const [editing, setEditing] = useState(false);
  const [draftVal, setDraftVal] = useState(finalValue ?? extractedValue ?? "");
  const [reason, setReason] = useState("");

  const displayVal = finalValue ?? extractedValue ?? "—";
  const statusLabel = reviewState !== "pending" ? reviewState : (extractionStatus ?? "missing");

  return (
    <div className="rounded border border-[var(--border)] bg-[var(--background)] p-2.5 text-sm">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <span className="font-medium">{label}</span>
          <Badge variant="neutral">{statusLabel}</Badge>
        </div>
        <div className="flex flex-wrap items-center gap-1">
          <Button type="button" size="sm" variant="ghost" onClick={onFocusSource} aria-label={`Highlight ${label} source`}>
            <Crosshair className="h-3.5 w-3.5" />
          </Button>
          {!disabled && (
            <>
              {extractedValue && (
                <Button
                  type="button"
                  size="sm"
                  variant="ghost"
                  onClick={() => onSubmit({ state: "accepted", value: extractedValue })}
                >
                  Accept
                </Button>
              )}
              <Button type="button" size="sm" variant="ghost" onClick={() => setEditing((v) => !v)}>
                {editing ? "Cancel" : "Correct"}
              </Button>
              <Button type="button" size="sm" variant="ghost" onClick={() => onSubmit({ state: "unreadable", reason: "Marked unreadable by clinician" })}>
                Unreadable
              </Button>
              <Button type="button" size="sm" variant="ghost" onClick={() => onSubmit({ state: "missing", reason: "Marked missing by clinician" })}>
                Missing
              </Button>
            </>
          )}
        </div>
      </div>

      <p className="mt-1 text-sm font-medium">{displayVal}</p>
      {extractedValue && finalValue && extractedValue !== finalValue && (
        <p className="text-xs text-[var(--foreground-muted)]">Original OCR: {extractedValue}</p>
      )}

      {editing && !disabled && (
        <div className="mt-2 space-y-2 border-t border-[var(--border)] pt-2">
          <Input
            aria-label={`Corrected ${label}`}
            value={draftVal}
            onChange={(e) => setDraftVal(e.target.value)}
            placeholder={`Enter verified ${label.toLowerCase()}`}
          />
          <Input
            aria-label={`Reason for ${label} correction`}
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            placeholder="Reason for correction (required)"
          />
          <Button
            type="button"
            size="sm"
            disabled={!draftVal.trim() || !reason.trim()}
            onClick={() => {
              onSubmit({ state: "corrected", value: draftVal.trim(), reason: reason.trim() });
              setEditing(false);
            }}
          >
            Save {fieldName} correction
          </Button>
        </div>
      )}
    </div>
  );
}
