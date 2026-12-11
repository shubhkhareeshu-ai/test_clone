import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BookOpen, FileText, Lightbulb, Sparkles } from "lucide-react";
import { apiRequest } from "../../services/api";
import type { Channel, ContentJob, ContentOpportunity, ScriptVersion } from "../../types/api";

export function ConceptStudioPage() {
  const queryClient = useQueryClient();
  const [channelId, setChannelId] = useState("");
  const [streamType, setStreamType] = useState<"longform_5m" | "standalone_short">("longform_5m");
  const [conceptPrompt, setConceptPrompt] = useState("");
  const [selectedJobId, setSelectedJobId] = useState<string | null>(null);

  const { data: channels = [] } = useQuery({
    queryKey: ["channels"],
    queryFn: () => apiRequest<Channel[]>("/channels"),
  });

  const activeChannelId = channelId || channels[0]?.id || "";

  const { data: opportunities = [] } = useQuery({
    queryKey: ["opportunities", activeChannelId],
    queryFn: () => apiRequest<ContentOpportunity[]>(`/opportunities?channel_id=${activeChannelId}`),
    enabled: Boolean(activeChannelId),
  });

  const { data: jobs = [] } = useQuery({
    queryKey: ["content-jobs"],
    queryFn: () => apiRequest<ContentJob[]>("/content"),
  });

  const { data: scripts = [] } = useQuery({
    queryKey: ["job-scripts", selectedJobId],
    queryFn: () => apiRequest<ScriptVersion[]>(`/content/${selectedJobId}/scripts`),
    enabled: Boolean(selectedJobId),
  });

  const discoverMutation = useMutation({
    mutationFn: () =>
      apiRequest("/opportunities/discover", {
        method: "POST",
        body: JSON.stringify({ channel_id: activeChannelId }),
      }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["opportunities", activeChannelId] }),
  });

  const createFromConceptMutation = useMutation({
    mutationFn: async () => {
      const job = await apiRequest<ContentJob>("/content/from-concept", {
        method: "POST",
        body: JSON.stringify({
          channel_id: activeChannelId,
          stream_type: streamType,
          concept_prompt: conceptPrompt,
        }),
      });
      await apiRequest(`/content/${job.id}/research`, { method: "POST", body: JSON.stringify({}) });
      await apiRequest(`/content/${job.id}/script`, { method: "POST", body: JSON.stringify({}) });
      return job;
    },
    onSuccess: (job) => {
      setConceptPrompt("");
      setSelectedJobId(job.id);
      queryClient.invalidateQueries({ queryKey: ["content-jobs"] });
    },
  });

  const createFromOppMutation = useMutation({
    mutationFn: async (oppId: string) => {
      const job = await apiRequest<ContentJob>("/content", {
        method: "POST",
        body: JSON.stringify({ opportunity_id: oppId }),
      });
      await apiRequest(`/content/${job.id}/research`, { method: "POST", body: JSON.stringify({}) });
      await apiRequest(`/content/${job.id}/script`, { method: "POST", body: JSON.stringify({}) });
      return job;
    },
    onSuccess: (job) => {
      setSelectedJobId(job.id);
      queryClient.invalidateQueries({ queryKey: ["content-jobs"] });
      queryClient.invalidateQueries({ queryKey: ["opportunities", activeChannelId] });
    },
  });

  function handleConceptSubmit(e: FormEvent) {
    e.preventDefault();
    if (!activeChannelId || !conceptPrompt.trim()) return;
    createFromConceptMutation.mutate();
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-semibold text-white">Concept Studio & Research Radar</h2>
          <p className="text-sm text-slate-400">
            Discover AI-ranked opportunities or pitch a custom video concept to generate verified dossiers and
            scripts.
          </p>
        </div>
        {channels.length > 0 && (
          <select
            value={activeChannelId}
            onChange={(e) => setChannelId(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-white"
          >
            {channels.map((ch) => (
              <option key={ch.id} value={ch.id}>
                {ch.name} ({ch.current_genre})
              </option>
            ))}
          </select>
        )}
      </div>

      <form
        onSubmit={handleConceptSubmit}
        className="space-y-3 rounded-xl border border-slate-800 bg-slate-900/60 p-5"
      >
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2 text-sm font-medium text-white">
            <Sparkles className="h-4 w-4 text-indigo-400" />
            Custom Concept Brief (&ldquo;Director&apos;s Prompt&rdquo;)
          </div>
          <select
            value={streamType}
            onChange={(e) => setStreamType(e.target.value as "longform_5m" | "standalone_short")}
            className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1 text-xs text-white"
          >
            <option value="longform_5m">~5-min Long-Form (16:9)</option>
            <option value="standalone_short">Standalone Viral Short (9:16)</option>
          </select>
        </div>
        <textarea
          rows={3}
          value={conceptPrompt}
          onChange={(e) => setConceptPrompt(e.target.value)}
          placeholder="Explain the exact video idea, angle, or twist you want the AI agents to research and script..."
          className="w-full rounded-lg border border-slate-700 bg-slate-950 p-3 text-sm text-white focus:border-indigo-500 focus:outline-none"
        />
        <button
          type="submit"
          disabled={!activeChannelId || createFromConceptMutation.isPending}
          className="rounded-lg bg-indigo-600 px-4 py-2 text-xs font-medium text-white hover:bg-indigo-500 disabled:opacity-50"
        >
          {createFromConceptMutation.isPending
            ? "Researching & Scripting..."
            : "Generate Dossier & Script"}
        </button>
      </form>

      <div className="grid gap-6 lg:grid-cols-2">
        <div className="space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="flex items-center gap-1.5 text-sm font-semibold text-slate-300">
              <Lightbulb className="h-4 w-4 text-amber-400" /> AI Opportunities ({opportunities.length})
            </h3>
            <button
              type="button"
              disabled={!activeChannelId || discoverMutation.isPending}
              onClick={() => discoverMutation.mutate()}
              className="rounded-lg border border-slate-700 px-2.5 py-1 text-xs text-slate-200 hover:bg-slate-800"
            >
              Discover Topics
            </button>
          </div>
          {opportunities.map((opp) => (
            <div
              key={opp.id}
              className="flex items-center justify-between rounded-xl border border-slate-800 bg-slate-900/50 p-4 text-xs"
            >
              <div>
                <div className="font-medium text-white">{opp.topic}</div>
                <div className="mt-1 text-slate-400">
                  Score: {opp.opportunity_score} · {opp.category} · {opp.status}
                </div>
              </div>
              {!opp.eligibility_blocked && opp.status === "PROPOSED" && (
                <button
                  type="button"
                  onClick={() => createFromOppMutation.mutate(opp.id)}
                  className="ml-3 rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-emerald-500"
                >
                  Script It
                </button>
              )}
            </div>
          ))}
        </div>

        <div className="space-y-3">
          <h3 className="flex items-center gap-1.5 text-sm font-semibold text-slate-300">
            <BookOpen className="h-4 w-4 text-indigo-400" /> Content Jobs & Scripts ({jobs.length})
          </h3>
          {jobs.map((job) => (
            <button
              key={job.id}
              type="button"
              onClick={() => setSelectedJobId(job.id)}
              className={`w-full rounded-xl border p-4 text-left text-xs transition ${
                selectedJobId === job.id
                  ? "border-indigo-500 bg-slate-900"
                  : "border-slate-800 bg-slate-900/50 hover:border-slate-700"
              }`}
            >
              <div className="flex items-center justify-between">
                <span className="font-medium text-white">{job.title}</span>
                <span className="rounded bg-slate-800 px-2 py-0.5 text-[11px] text-indigo-300">
                  {job.status}
                </span>
              </div>
              <div className="mt-1 text-slate-400">
                {job.stream_type} ({job.format}) · {job.input_mode}
              </div>
            </button>
          ))}

          {scripts[0] && (
            <div className="space-y-2 rounded-xl border border-slate-800 bg-slate-950 p-4 text-xs">
              <div className="flex items-center justify-between text-slate-300">
                <span className="inline-flex items-center gap-1 font-medium text-white">
                  <FileText className="h-3.5 w-3.5 text-indigo-400" /> Script v{scripts[0].version_number} (
                  {scripts[0].storytelling_pattern})
                </span>
                <span className="text-emerald-400">
                  Originality: {Math.round(scripts[0].originality_score * 100)}%
                </span>
              </div>
              <pre className="whitespace-pre-wrap text-slate-300">
                {scripts[0].script_content.full_narration}
              </pre>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
