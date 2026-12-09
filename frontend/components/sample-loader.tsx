"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { SAMPLE_PATIENTS } from "@/lib/samples";

export function SampleLoader() {
  const qc = useQueryClient();
  const router = useRouter();

  const load = useMutation({
    mutationFn: async () => {
      for (const p of SAMPLE_PATIENTS) {
        await api.createPatient(p);
      }
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["patients"] });
      router.refresh();
    },
  });

  return (
    <div>
      <button
        onClick={() => load.mutate()}
        disabled={load.isPending}
        className="rounded bg-[var(--color-accent)] px-4 py-2 text-sm font-medium text-white hover:bg-[var(--color-accent-hover)] disabled:opacity-50"
      >
        {load.isPending ? "Loading samples…" : "Load 3 sample patients"}
      </button>
      {load.error && (
        <div className="mt-2 text-sm text-[var(--color-high)]">
          {(load.error as Error).message}
        </div>
      )}
    </div>
  );
}
