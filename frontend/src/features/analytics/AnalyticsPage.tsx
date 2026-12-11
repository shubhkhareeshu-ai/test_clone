import { useQuery } from "@tanstack/react-query";
import { Activity, BarChart3, TrendingUp } from "lucide-react";
import { apiRequest } from "../../services/api";
import type { AnalyticsOverview, DiagnosisItem } from "../../types/api";

export function AnalyticsPage() {
  const { data: overview } = useQuery({
    queryKey: ["analytics-overview"],
    queryFn: () => apiRequest<AnalyticsOverview>("/analytics/overview"),
  });

  const { data: diagnoses = [] } = useQuery({
    queryKey: ["analytics-diagnoses"],
    queryFn: () => apiRequest<DiagnosisItem[]>("/analytics/diagnoses"),
  });

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-semibold text-white">Cross-Platform Analytics & Diagnosis</h2>
        <p className="text-sm text-slate-400">
          Platform-accurate YouTube & Instagram metrics, missing-data integrity, and evidence-backed diagnoses.
        </p>
      </div>

      {overview && (
        <div className="grid gap-4 md:grid-cols-3">
          <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
            <div className="flex items-center gap-2 text-xs font-medium text-indigo-300">
              <BarChart3 className="h-4 w-4" /> YouTube Metrics
            </div>
            <div className="mt-2 text-2xl font-bold text-white">
              {Math.round(overview.youtube.totals.views ?? 0)} Views
            </div>
            <div className="mt-1 text-xs text-slate-400">
              Published: {overview.youtube.published} · Likes:{" "}
              {Math.round(overview.youtube.totals.likes ?? 0)}
            </div>
          </div>

          <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
            <div className="flex items-center gap-2 text-xs font-medium text-pink-300">
              <TrendingUp className="h-4 w-4" /> Instagram Insights
            </div>
            <div className="mt-2 text-2xl font-bold text-white">
              {Math.round(overview.instagram.totals.plays ?? 0)} Plays
            </div>
            <div className="mt-1 text-xs text-slate-400">
              Reach: {Math.round(overview.instagram.totals.reach ?? 0)} · Saves:{" "}
              {Math.round(overview.instagram.totals.saves ?? 0)}
            </div>
          </div>

          <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
            <div className="flex items-center gap-2 text-xs font-medium text-emerald-300">
              <Activity className="h-4 w-4" /> Content Stream Funnel
            </div>
            <div className="mt-2 text-sm text-slate-200">
              5-min Pillar: {overview.content_streams.longform_5m}
            </div>
            <div className="text-sm text-slate-200">
              Derived Shorts: {overview.content_streams.derived_short} · Standalone:{" "}
              {overview.content_streams.standalone_short}
            </div>
          </div>
        </div>
      )}

      <div className="space-y-3">
        <h3 className="text-sm font-semibold text-slate-300">
          Evidence-Based Diagnosis Reports ({diagnoses.length})
        </h3>
        {diagnoses.length === 0 ? (
          <div className="rounded-xl border border-dashed border-slate-800 p-8 text-center text-xs text-slate-400">
            No diagnosis reports generated yet. Sync analytics snapshots for published posts to generate
            diagnoses.
          </div>
        ) : (
          diagnoses.map((d) => (
            <div key={d.id} className="space-y-2 rounded-xl border border-slate-800 bg-slate-900/50 p-4 text-xs">
              <div className="flex items-center justify-between">
                <span className="font-semibold text-white">{d.problem}</span>
                <span className="rounded bg-slate-800 px-2 py-0.5 text-[11px] text-amber-300">
                  {d.comparability_level} · confidence: {d.confidence}
                </span>
              </div>
              {d.supporting_evidence.length > 0 && (
                <div className="text-slate-300">Evidence: {d.supporting_evidence.join("; ")}</div>
              )}
              <div className="text-indigo-300">Next Action: {d.recommended_next_action}</div>
            </div>
          ))
        )}
      </div>
    </div>
  );
}
