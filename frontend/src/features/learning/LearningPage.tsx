import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Brain, CheckCircle2, FlaskConical } from "lucide-react";
import { apiRequest } from "../../services/api";
import type { LearningRecordItem, MemoryItemType } from "../../types/api";

export function LearningPage() {
  const queryClient = useQueryClient();

  const { data: learnings = [] } = useQuery({
    queryKey: ["learning-records"],
    queryFn: () => apiRequest<LearningRecordItem[]>("/learning"),
  });

  const { data: memories = [] } = useQuery({
    queryKey: ["memory-items"],
    queryFn: () => apiRequest<MemoryItemType[]>("/memory"),
  });

  const applyMutation = useMutation({
    mutationFn: (id: string) =>
      apiRequest(`/learning/${id}/apply-strategy`, {
        method: "POST",
        body: JSON.stringify({ auto_apply_low_risk: true }),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["learning-records"] });
      queryClient.invalidateQueries({ queryKey: ["memory-items"] });
    },
  });

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-semibold text-white">Learning, Experiments & Memory</h2>
        <p className="text-sm text-slate-400">
          Evidence-validated strategy evolution, 3-tier risk governance, and channel-isolated 4-layer memory.
        </p>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <div className="space-y-3">
          <h3 className="flex items-center gap-1.5 text-sm font-semibold text-slate-300">
            <FlaskConical className="h-4 w-4 text-indigo-400" /> Learning Records ({learnings.length})
          </h3>
          {learnings.length === 0 ? (
            <div className="rounded-xl border border-dashed border-slate-800 p-8 text-center text-xs text-slate-400">
              No learning records yet.
            </div>
          ) : (
            learnings.map((l) => (
              <div
                key={l.id}
                className="space-y-2 rounded-xl border border-slate-800 bg-slate-900/50 p-4 text-xs"
              >
                <div className="flex items-center justify-between">
                  <span className="rounded bg-indigo-500/15 px-2 py-0.5 text-[11px] font-medium text-indigo-300">
                    {l.risk_level} · {l.evidence_strength} (n={l.sample_size})
                  </span>
                  <span className="rounded-full bg-slate-800 px-2 py-0.5 text-[11px] text-emerald-300">
                    {l.status}
                  </span>
                </div>
                <div className="font-medium text-white">{l.hypothesis}</div>
                <div className="text-slate-400">{l.observation}</div>
                {l.status === "VALIDATED" && l.risk_level !== "level_3_high" && (
                  <button
                    type="button"
                    onClick={() => applyMutation.mutate(l.id)}
                    className="inline-flex items-center gap-1 rounded bg-emerald-600 px-2.5 py-1 text-[11px] font-medium text-white hover:bg-emerald-500"
                  >
                    <CheckCircle2 className="h-3 w-3" /> Apply to Strategy
                  </button>
                )}
              </div>
            ))
          )}
        </div>

        <div className="space-y-3">
          <h3 className="flex items-center gap-1.5 text-sm font-semibold text-slate-300">
            <Brain className="h-4 w-4 text-pink-400" /> 4-Layer Memory ({memories.length})
          </h3>
          {memories.length === 0 ? (
            <div className="rounded-xl border border-dashed border-slate-800 p-8 text-center text-xs text-slate-400">
              No memories stored yet.
            </div>
          ) : (
            memories.map((m) => (
              <div
                key={m.id}
                className="space-y-1 rounded-xl border border-slate-800 bg-slate-900/50 p-4 text-xs"
              >
                <div className="flex items-center justify-between">
                  <span className="rounded bg-slate-800 px-2 py-0.5 text-[11px] uppercase text-pink-300">
                    {m.memory_type}
                  </span>
                  <span className="text-slate-400">
                    {m.status} · v{m.version}
                  </span>
                </div>
                <div className="text-slate-200">{m.content}</div>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
