import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, GitBranch, Pause, Play, Square, XCircle } from "lucide-react";
import { apiRequest } from "../../services/api";
import type { WorkflowDefinition, WorkflowEvent, WorkflowRun } from "../../types/api";

const STATUS_BADGE: Record<string, string> = {
  SUCCEEDED: "bg-emerald-500/15 text-emerald-300",
  RUNNING: "bg-indigo-500/20 text-indigo-300",
  READY: "bg-sky-500/15 text-sky-300",
  BLOCKED: "bg-amber-500/20 text-amber-300",
  RETRY_WAIT: "bg-orange-500/20 text-orange-300",
  PAUSED: "bg-slate-700 text-slate-300",
  FAILED: "bg-red-500/20 text-red-300",
  CANCELLED: "bg-slate-800 text-slate-400",
  SKIPPED: "bg-slate-800/60 text-slate-500",
  PENDING: "bg-slate-800 text-slate-400",
};

export function WorkflowsPage() {
  const queryClient = useQueryClient();
  const [selectedRunId, setSelectedRunId] = useState<string | null>(null);

  const { data: definitions = [] } = useQuery({
    queryKey: ["workflow-definitions"],
    queryFn: () => apiRequest<WorkflowDefinition[]>("/workflows/definitions"),
  });

  const { data: runs = [], isLoading } = useQuery({
    queryKey: ["workflow-runs"],
    queryFn: () => apiRequest<WorkflowRun[]>("/workflows"),
    refetchInterval: 4000,
  });

  const { data: events = [] } = useQuery({
    queryKey: ["workflow-events", selectedRunId],
    queryFn: () => apiRequest<WorkflowEvent[]>(`/workflows/${selectedRunId}/events`),
    enabled: Boolean(selectedRunId),
  });

  const seedMutation = useMutation({
    mutationFn: () =>
      apiRequest<WorkflowDefinition>("/workflows/definitions/seed-defaults", { method: "POST" }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["workflow-definitions"] }),
  });

  const startRunMutation = useMutation({
    mutationFn: (definitionId: string) =>
      apiRequest<WorkflowRun>("/workflows/runs", {
        method: "POST",
        body: JSON.stringify({
          workflow_definition_id: definitionId,
          context: { stream_type: "longform_5m", approval_policy: "approval_required" },
        }),
      }),
    onSuccess: (run) => {
      setSelectedRunId(run.id);
      queryClient.invalidateQueries({ queryKey: ["workflow-runs"] });
    },
  });

  const controlMutation = useMutation({
    mutationFn: ({ runId, action }: { runId: string; action: "pause" | "resume" | "cancel" }) =>
      apiRequest<WorkflowRun>(`/workflows/${runId}/${action}`, { method: "POST" }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["workflow-runs"] });
      queryClient.invalidateQueries({ queryKey: ["workflow-events", selectedRunId] });
    },
  });

  const approvalMutation = useMutation({
    mutationFn: ({
      runId,
      stepKey,
      approved,
    }: {
      runId: string;
      stepKey: string;
      approved: boolean;
    }) =>
      apiRequest<WorkflowRun>(`/workflows/${runId}/steps/${stepKey}/resolve-approval`, {
        method: "POST",
        body: JSON.stringify({ approved }),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["workflow-runs"] });
      queryClient.invalidateQueries({ queryKey: ["workflow-events", selectedRunId] });
    },
  });

  const selectedRun = runs.find((r) => r.id === selectedRunId) ?? runs[0] ?? null;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-semibold text-white">Durable Workflow Engine</h2>
          <p className="text-sm text-slate-400">
            PostgreSQL-backed DAG state machine, worker leases, approval gates, and recovery logs.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => seedMutation.mutate()}
            disabled={seedMutation.isPending}
            className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs font-medium text-slate-200 hover:bg-slate-800"
          >
            Seed Production DAG
          </button>
          {definitions[0] && (
            <button
              type="button"
              onClick={() => startRunMutation.mutate(definitions[0].id)}
              disabled={startRunMutation.isPending}
              className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-2 text-xs font-medium text-white hover:bg-indigo-500"
            >
              <Play className="h-3.5 w-3.5" /> Trigger Test Run ({definitions[0].name} v
              {definitions[0].version})
            </button>
          )}
        </div>
      </div>

      {isLoading ? (
        <div className="text-sm text-slate-400">Loading workflow runs...</div>
      ) : runs.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-800 p-10 text-center text-sm text-slate-400">
          No workflow runs yet. Click &ldquo;Seed Production DAG&rdquo; then trigger a run.
        </div>
      ) : (
        <div className="grid gap-6 lg:grid-cols-3">
          <div className="space-y-3">
            {runs.map((run) => (
              <button
                key={run.id}
                type="button"
                onClick={() => setSelectedRunId(run.id)}
                className={`w-full rounded-xl border p-4 text-left transition ${
                  selectedRun?.id === run.id
                    ? "border-indigo-500 bg-slate-900"
                    : "border-slate-800 bg-slate-900/50 hover:border-slate-700"
                }`}
              >
                <div className="flex items-center justify-between">
                  <span className="inline-flex items-center gap-1.5 text-xs font-medium text-white">
                    <GitBranch className="h-3.5 w-3.5 text-indigo-400" />
                    {run.id.slice(0, 8)}
                  </span>
                  <span
                    className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${
                      STATUS_BADGE[run.status] ?? "bg-slate-800 text-slate-300"
                    }`}
                  >
                    {run.status}
                  </span>
                </div>
                <div className="mt-2 text-xs text-slate-400">
                  Step: {run.current_step ?? "Queued"} · {run.steps.length} DAG nodes
                </div>
              </button>
            ))}
          </div>

          {selectedRun && (
            <div className="space-y-4 rounded-xl border border-slate-800 bg-slate-900/60 p-5 lg:col-span-2">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3">
                <div>
                  <div className="text-sm font-semibold text-white">Run {selectedRun.id}</div>
                  <div className="text-xs text-slate-400">
                    Correlation: {selectedRun.correlation_id}
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => controlMutation.mutate({ runId: selectedRun.id, action: "pause" })}
                    className="inline-flex items-center gap-1 rounded-md border border-slate-700 px-2.5 py-1 text-xs text-slate-200 hover:bg-slate-800"
                  >
                    <Pause className="h-3 w-3" /> Pause
                  </button>
                  <button
                    type="button"
                    onClick={() => controlMutation.mutate({ runId: selectedRun.id, action: "resume" })}
                    className="inline-flex items-center gap-1 rounded-md border border-slate-700 px-2.5 py-1 text-xs text-slate-200 hover:bg-slate-800"
                  >
                    <Play className="h-3 w-3" /> Resume
                  </button>
                  <button
                    type="button"
                    onClick={() => controlMutation.mutate({ runId: selectedRun.id, action: "cancel" })}
                    className="inline-flex items-center gap-1 rounded-md border border-red-500/40 px-2.5 py-1 text-xs text-red-300 hover:bg-red-500/10"
                  >
                    <Square className="h-3 w-3" /> Cancel
                  </button>
                </div>
              </div>

              <div className="space-y-2">
                {selectedRun.steps.map((step) => (
                  <div
                    key={step.id}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-800 bg-slate-950 px-3 py-2 text-xs"
                  >
                    <div>
                      <span className="font-medium text-white">{step.step_key}</span>
                      <span className="ml-2 text-slate-500">
                        ({step.agent_id ?? step.step_type} · {step.queue_class})
                      </span>
                    </div>
                    <div className="flex items-center gap-2">
                      {step.status === "BLOCKED" && step.step_type === "human_approval" && (
                        <>
                          <button
                            type="button"
                            onClick={() =>
                              approvalMutation.mutate({
                                runId: selectedRun.id,
                                stepKey: step.step_key,
                                approved: true,
                              })
                            }
                            className="inline-flex items-center gap-1 rounded bg-emerald-600 px-2 py-0.5 text-[11px] font-medium text-white hover:bg-emerald-500"
                          >
                            <CheckCircle2 className="h-3 w-3" /> Approve
                          </button>
                          <button
                            type="button"
                            onClick={() =>
                              approvalMutation.mutate({
                                runId: selectedRun.id,
                                stepKey: step.step_key,
                                approved: false,
                              })
                            }
                            className="inline-flex items-center gap-1 rounded bg-red-600/80 px-2 py-0.5 text-[11px] font-medium text-white hover:bg-red-500"
                          >
                            <XCircle className="h-3 w-3" /> Reject
                          </button>
                        </>
                      )}
                      <span
                        className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${
                          STATUS_BADGE[step.status] ?? "bg-slate-800 text-slate-300"
                        }`}
                      >
                        {step.status}
                      </span>
                    </div>
                  </div>
                ))}
              </div>

              {events.length > 0 && (
                <div className="border-t border-slate-800 pt-3">
                  <div className="mb-2 text-xs font-medium text-slate-400">Audit Event History</div>
                  <div className="max-h-40 space-y-1 overflow-y-auto text-[11px] text-slate-300">
                    {events.map((ev) => (
                      <div key={ev.id} className="flex justify-between rounded bg-slate-950 px-2 py-1">
                        <span>{ev.event_type}</span>
                        <span className="text-slate-500">
                          {new Date(ev.created_at).toLocaleTimeString()}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
