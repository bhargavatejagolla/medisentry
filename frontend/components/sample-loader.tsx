"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { queryKeys } from "@/lib/query/keys";
import { SAMPLE_PATIENTS } from "@/lib/samples";
import { Button } from "@/components/ui";
import { useToast } from "@/components/feedback/toast-provider";

export function SampleLoader() {
  const qc = useQueryClient();
  const router = useRouter();
  const { toast } = useToast();

  const load = useMutation({
    mutationFn: async () => {
      for (const p of SAMPLE_PATIENTS) {
        await api.createPatient(p);
      }
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: queryKeys.patients.all });
      qc.invalidateQueries({ queryKey: queryKeys.dashboard.summary });
      toast({
        tone: "success",
        title: "Sample patients loaded",
        description: "3 sample patient records added to the database.",
      });
      router.refresh();
    },
    onError: (err) => {
      toast({
        tone: "error",
        title: "Failed to load samples",
        description: (err as Error).message,
      });
    },
  });

  if (process.env.NODE_ENV !== "development") {
    return null;
  }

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
