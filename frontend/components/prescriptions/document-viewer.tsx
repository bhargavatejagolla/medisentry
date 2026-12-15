"use client";

import { useState } from "react";
import { ChevronLeft, ChevronRight, ExternalLink, RotateCw, ZoomIn, ZoomOut } from "lucide-react";
import { api } from "@/lib/api";
import { Button, Badge } from "@/components/ui";
import { useToast } from "@/components/feedback/toast-provider";

type HighlightBox = {
  x_min: number;
  y_min: number;
  x_max: number;
  y_max: number;
  approximate?: boolean;
};

export function DocumentViewer({
  patientId,
  documentId,
  filename,
  contentType,
  pages,
  activePage,
  onPageChange,
  highlightBox,
  highlightText,
}: {
  patientId: string;
  documentId: string;
  filename: string;
  contentType: string;
  pages: Array<{ page_number: number; width_px?: number | null; height_px?: number | null; page_ocr_confidence?: number | null }>;
  activePage: number;
  onPageChange: (page: number) => void;
  highlightBox?: HighlightBox | null;
  highlightText?: string | null;
}) {
  const { toast } = useToast();
  const [signedUrl, setSignedUrl] = useState<string | null>(null);
  const [zoom, setZoom] = useState<number>(100);
  const [rotation, setRotation] = useState<number>(0);

  async function loadPreview() {
    try {
      const res = await api.getPatientDocumentDownload(patientId, documentId);
      setSignedUrl(res.signed_url);
    } catch (err) {
      toast({ tone: "error", title: "Preview unavailable", description: (err as Error).message });
    }
  }

  const currentPageMeta = pages.find((p) => p.page_number === activePage);
  const pageWidth = currentPageMeta?.width_px || 1000;
  const pageHeight = currentPageMeta?.height_px || 1400;

  return (
    <section
      aria-label="Original prescription document viewer"
      className="flex flex-col gap-3 rounded-[var(--radius-lg)] border border-[var(--border)] bg-[var(--surface)] p-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border)] pb-3">
        <div className="min-w-0">
          <h2 className="type-h2 truncate">{filename}</h2>
          <p className="type-small text-[var(--foreground-muted)]">
            {contentType} · Page {activePage} of {Math.max(1, pages.length)}
            {currentPageMeta?.page_ocr_confidence != null
              ? ` · Page OCR ${(currentPageMeta.page_ocr_confidence * 100).toFixed(0)}%`
              : ""}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          <Button type="button" size="sm" variant="ghost" onClick={() => setZoom((z) => Math.max(50, z - 25))} aria-label="Zoom out">
            <ZoomOut className="h-4 w-4" />
          </Button>
          <span className="text-xs font-medium tabular-nums">{zoom}%</span>
          <Button type="button" size="sm" variant="ghost" onClick={() => setZoom((z) => Math.min(200, z + 25))} aria-label="Zoom in">
            <ZoomIn className="h-4 w-4" />
          </Button>
          <Button type="button" size="sm" variant="ghost" onClick={() => setRotation((r) => (r + 90) % 360)} aria-label="Rotate preview">
            <RotateCw className="h-4 w-4" />
          </Button>
          {pages.length > 1 && (
            <>
              <Button
                type="button"
                size="sm"
                variant="ghost"
                disabled={activePage <= 1}
                onClick={() => onPageChange(activePage - 1)}
                aria-label="Previous page"
              >
                <ChevronLeft className="h-4 w-4" />
              </Button>
              <Button
                type="button"
                size="sm"
                variant="ghost"
                disabled={activePage >= pages.length}
                onClick={() => onPageChange(activePage + 1)}
                aria-label="Next page"
              >
                <ChevronRight className="h-4 w-4" />
              </Button>
            </>
          )}
          <Button type="button" size="sm" variant="secondary" onClick={() => void loadPreview()}>
            <ExternalLink className="mr-1.5 h-3.5 w-3.5" />
            {signedUrl ? "Refresh URL" : "Load Document"}
          </Button>
        </div>
      </div>

      {highlightText && (
        <div className="rounded border border-[var(--border)] bg-[var(--surface-muted)] px-3 py-2 text-xs">
          <span className="font-semibold">Selected source OCR:</span> {highlightText}
          {highlightBox && (
            <span className="ml-2 text-[var(--foreground-muted)]">
              [x:{highlightBox.x_min}–{highlightBox.x_max}, y:{highlightBox.y_min}–{highlightBox.y_max}]
              {highlightBox.approximate ? " (approximate)" : ""}
            </span>
          )}
        </div>
      )}

      <div className="relative min-h-[380px] overflow-auto rounded border border-[var(--border)] bg-[var(--background)] p-3">
        {!signedUrl ? (
          <div className="flex h-[340px] flex-col items-center justify-center gap-2 text-center">
            <p className="type-small text-[var(--foreground-muted)]">
              Private document bytes are protected by short-lived signed URLs.
            </p>
            <Button type="button" variant="secondary" onClick={() => void loadPreview()}>
              Load Private Prescription Preview
            </Button>
          </div>
        ) : contentType === "application/pdf" ? (
          <iframe
            src={signedUrl}
            title={filename}
            className="h-[520px] w-full rounded border-0"
          />
        ) : (
          <div
            className="relative inline-block origin-top-left transition-transform"
            style={{ transform: `scale(${zoom / 100}) rotate(${rotation}deg)` }}
          >
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src={signedUrl} alt={filename} className="max-w-full rounded" />
            {highlightBox && (
              <div
                aria-label="Highlighted source region"
                className="pointer-events-none absolute border-2 border-amber-500 bg-amber-400/20"
                style={{
                  left: `${(highlightBox.x_min / pageWidth) * 100}%`,
                  top: `${(highlightBox.y_min / pageHeight) * 100}%`,
                  width: `${Math.max(2, ((highlightBox.x_max - highlightBox.x_min) / pageWidth) * 100)}%`,
                  height: `${Math.max(2, ((highlightBox.y_max - highlightBox.y_min) / pageHeight) * 100)}%`,
                }}
              />
            )}
          </div>
        )}
      </div>

      {highlightBox && (
        <div className="flex items-center gap-2 text-xs text-[var(--foreground-muted)]">
          <Badge variant="neutral">Page {activePage}</Badge>
          <span>Original document remains immutable during clinician rotation/zoom.</span>
        </div>
      )}
    </section>
  );
}
