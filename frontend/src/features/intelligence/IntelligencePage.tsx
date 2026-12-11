import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle, Globe, Plus, RefreshCw } from "lucide-react";
import { apiRequest } from "../../services/api";
import type { IntelligenceSource, KnowledgeItem } from "../../types/api";

export function IntelligencePage() {
  const queryClient = useQueryClient();
  const [name, setName] = useState("");
  const [sourceUrl, setSourceUrl] = useState("");
  const [sourceType, setSourceType] = useState("trends");
  const [accessMethod, setAccessMethod] = useState("rss_feed");

  const { data: sources = [] } = useQuery({
    queryKey: ["intelligence-sources"],
    queryFn: () => apiRequest<IntelligenceSource[]>("/intelligence/sources"),
  });

  const { data: knowledge = [] } = useQuery({
    queryKey: ["knowledge"],
    queryFn: () => apiRequest<KnowledgeItem[]>("/knowledge"),
  });

  const addSourceMutation = useMutation({
    mutationFn: () =>
      apiRequest<IntelligenceSource>("/intelligence/sources", {
        method: "POST",
        body: JSON.stringify({
          name,
          source_url: sourceUrl,
          source_type: sourceType,
          access_method: accessMethod,
        }),
      }),
    onSuccess: () => {
      setName("");
      setSourceUrl("");
      queryClient.invalidateQueries({ queryKey: ["intelligence-sources"] });
    },
  });

  const fetchMutation = useMutation({
    mutationFn: (sourceId: string) =>
      apiRequest(`/intelligence/sources/${sourceId}/fetch`, {
        method: "POST",
        body: JSON.stringify({ auto_extract: true }),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["intelligence-sources"] });
      queryClient.invalidateQueries({ queryKey: ["knowledge"] });
    },
  });

  const reviewMutation = useMutation({
    mutationFn: ({ id, status }: { id: string; status: string }) =>
      apiRequest(`/knowledge/${id}/review`, {
        method: "POST",
        body: JSON.stringify({ verification_status: status }),
      }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["knowledge"] }),
  });

  function handleAdd(e: FormEvent) {
    e.preventDefault();
    if (!name.trim() || !sourceUrl.trim()) return;
    addSourceMutation.mutate();
  }

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-semibold text-white">External Intelligence & Knowledge</h2>
        <p className="text-sm text-slate-400">
          Monitor permitted sources, deduplicate ingested trends, and verify extracted knowledge with provenance.
        </p>
      </div>

      <form
        onSubmit={handleAdd}
        className="grid gap-3 rounded-xl border border-slate-800 bg-slate-900/60 p-5 md:grid-cols-5"
      >
        <input
          type="text"
          placeholder="Source Name (e.g. AI News RSS)"
          value={name}
          onChange={(e) => setName(e.target.value)}
          required
          className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
        />
        <input
          type="url"
          placeholder="https://..."
          value={sourceUrl}
          onChange={(e) => setSourceUrl(e.target.value)}
          required
          className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white md:col-span-2"
        />
        <div className="flex gap-2">
          <select
            value={sourceType}
            onChange={(e) => setSourceType(e.target.value)}
            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2 py-2 text-xs text-white"
          >
            <option value="trends">Trends</option>
            <option value="platform">Platform</option>
            <option value="competitor">Competitor</option>
            <option value="audience">Audience</option>
          </select>
          <select
            value={accessMethod}
            onChange={(e) => setAccessMethod(e.target.value)}
            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2 py-2 text-xs text-white"
          >
            <option value="rss_feed">RSS Feed</option>
            <option value="official_api">Official API</option>
            <option value="user_provided">User Provided</option>
          </select>
        </div>
        <button
          type="submit"
          disabled={addSourceMutation.isPending}
          className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-2 text-sm font-medium text-white hover:bg-indigo-500"
        >
          <Plus className="h-4 w-4" /> Add Source
        </button>
      </form>

      <div className="grid gap-6 lg:grid-cols-2">
        <div className="space-y-3">
          <h3 className="text-sm font-semibold text-slate-300">Source Registry ({sources.length})</h3>
          {sources.map((src) => (
            <div
              key={src.id}
              className="flex items-center justify-between rounded-xl border border-slate-800 bg-slate-900/50 p-4"
            >
              <div className="min-w-0">
                <div className="flex items-center gap-2">
                  <Globe className="h-4 w-4 text-indigo-400" />
                  <span className="font-medium text-white">{src.name}</span>
                  <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[11px] text-slate-300">
                    {src.access_method}
                  </span>
                </div>
                <div className="mt-1 truncate text-xs text-slate-500">{src.source_url}</div>
              </div>
              <button
                type="button"
                onClick={() => fetchMutation.mutate(src.id)}
                disabled={fetchMutation.isPending}
                className="ml-3 inline-flex items-center gap-1 rounded-lg border border-slate-700 px-2.5 py-1.5 text-xs text-slate-200 hover:bg-slate-800"
              >
                <RefreshCw className="h-3.5 w-3.5" /> Fetch
              </button>
            </div>
          ))}
        </div>

        <div className="space-y-3">
          <h3 className="text-sm font-semibold text-slate-300">
            Extracted Knowledge ({knowledge.length})
          </h3>
          {knowledge.map((k) => (
            <div
              key={k.id}
              className="space-y-2 rounded-xl border border-slate-800 bg-slate-900/50 p-4 text-xs"
            >
              <div className="flex items-center justify-between">
                <span className="rounded bg-indigo-500/15 px-2 py-0.5 text-[11px] font-medium uppercase text-indigo-300">
                  {k.knowledge_type}
                </span>
                <span
                  className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-medium ${
                    k.verification_status === "VERIFIED"
                      ? "bg-emerald-500/15 text-emerald-300"
                      : k.verification_status === "CONTRADICTED"
                        ? "bg-amber-500/20 text-amber-300"
                        : "bg-slate-800 text-slate-300"
                  }`}
                >
                  {k.verification_status === "CONTRADICTED" && <AlertTriangle className="h-3 w-3" />}
                  {k.verification_status}
                </span>
              </div>
              <p className="text-sm text-slate-100">{k.claim_text}</p>
              <div className="flex items-center justify-between text-[11px] text-slate-500">
                <span>Evidence refs: {k.evidences.length}</span>
                {k.verification_status !== "VERIFIED" && (
                  <button
                    type="button"
                    onClick={() => reviewMutation.mutate({ id: k.id, status: "VERIFIED" })}
                    className="inline-flex items-center gap-1 rounded bg-emerald-600/80 px-2 py-0.5 text-[11px] text-white hover:bg-emerald-500"
                  >
                    <CheckCircle className="h-3 w-3" /> Verify
                  </button>
                )}
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
