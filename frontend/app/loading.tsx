import { Activity } from "lucide-react";

export default function Loading() {
  return (
    <div
      role="status"
      aria-live="polite"
      className="fixed inset-0 z-50 flex flex-col items-center justify-center bg-[#02080E] text-[#E8F4F5]"
    >
      {/* Subtle deep-night radial glow */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute h-80 w-80 rounded-full bg-[#22C7C0]/10 blur-[120px]"
      />

      <div className="relative flex flex-col items-center">
        {/* Dual counter-rotating orbital rings + glass emblem */}
        <div className="relative flex h-24 w-24 items-center justify-center">
          <div
            aria-hidden="true"
            className="absolute inset-0 animate-spin rounded-full border border-transparent border-t-[#22C7C0]/80 border-r-[#69D9F0]/40 [animation-duration:1.4s]"
          />
          <div
            aria-hidden="true"
            className="absolute inset-2.5 animate-spin rounded-full border border-transparent border-b-[#A99BFF]/75 border-l-[#22C7C0]/35 [animation-direction:reverse] [animation-duration:2.1s]"
          />
          <div className="relative flex h-14 w-14 items-center justify-center rounded-2xl border border-[#69D9F0]/30 bg-gradient-to-br from-[#103242]/70 to-[#041018]/80 shadow-[inset_0_1px_0_rgba(232,244,245,0.22),0_0_32px_rgba(34,199,192,0.28)] backdrop-blur-xl">
            <Activity className="h-6 w-6 animate-pulse text-[#69D9F0]" />
          </div>
        </div>

        <div className="mt-5 text-center">
          <div className="text-xs font-semibold tracking-[0.26em] text-[#E8F4F5]">
            MEDISENTRY
          </div>
          <div className="mt-1.5 flex items-center justify-center gap-2 text-[11px] font-medium text-[#8BA9B8]">
            <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-[#22C7C0]" />
            <span>Loading clinical workspace…</span>
          </div>
        </div>
      </div>
    </div>
  );
}
