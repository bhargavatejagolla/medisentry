"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { queryKeys } from "@/lib/query/keys";
import { SAMPLE_PATIENTS } from "@/lib/samples";
import { Button } from "@/components/ui";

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
      qc.invalidateQueries({ queryKey: queryKeys.patients.all });
      qc.invalidateQueries({ queryKey: queryKeys.dashboard.summary });
      router.refresh();
    },
  });

  return (
    <div>
      <Button
        onClick={() => load.mutate()}
        disabled={load.isPending}
        variant="primary"
      >
        {load.isPending ? "Loading samples…" : "Load 3 sample patients"}
      </Button>
      {load.error && (
        <div className="mt-2 text-sm text-[var(--severity-high-fg)]">
          {(load.error as Error).message}
        </div>
      )}
    </div>
  );
}
