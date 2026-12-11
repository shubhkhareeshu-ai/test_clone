import { useState, type ChangeEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Clapperboard, Film, RefreshCw, ShieldCheck, Upload, XCircle } from "lucide-react";
import { apiRequest } from "../../services/api";
import { useAuthStore } from "../../stores/authStore";
import type {
  ApprovalItem,
  ContentJob,
  PublishingPackage,
  RendersResponse,
  SceneItem,
} from "../../types/api";

export function ProductionInspectorPage() {
  const queryClient = useQueryClient();
  const [selectedJobId, setSelectedJobId] = useState<string | null>(null);

  const { data: jobs = [] } = useQuery({
    queryKey: ["content-jobs"],
    queryFn: () => apiRequest<ContentJob[]>("/content"),
  });

  const activeJobId = selectedJobId || jobs[0]?.id || null;

  const { data: scenes = [] } = useQuery({
    queryKey: ["job-scenes", activeJobId],
    queryFn: () => apiRequest<SceneItem[]>(`/content/${activeJobId}/scenes`),
    enabled: Boolean(activeJobId),
  });

  const { data: pkg } = useQuery({
    queryKey: ["job-package", activeJobId],
    queryFn: () => apiRequest<PublishingPackage>(`/content/${activeJobId}/package`),
    enabled: Boolean(activeJobId),
    retry: false,
  });

  const { data: rendersData } = useQuery({
    queryKey: ["job-renders", activeJobId],
    queryFn: () => apiRequest<RendersResponse>(`/content/${activeJobId}/renders`),
    enabled: Boolean(activeJobId),
  });

  const { data: approvals = [] } = useQuery({
    queryKey: ["approvals"],
    queryFn: () => apiRequest<ApprovalItem[]>("/approvals"),
  });

  const produceMutation = useMutation({
    mutationFn: (jobId: string) =>
      apiRequest(`/content/${jobId}/produce`, {
        method: "POST",
        body: JSON.stringify({ repurpose_shorts: true, run_qa: true }),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["content-jobs"] });
      queryClient.invalidateQueries({ queryKey: ["job-scenes", activeJobId] });
      queryClient.invalidateQueries({ queryKey: ["job-package", activeJobId] });
      queryClient.invalidateQueries({ queryKey: ["job-renders", activeJobId] });
      queryClient.invalidateQueries({ queryKey: ["approvals"] });
    },
  });

  const regenSceneMutation = useMutation({
    mutationFn: (sceneId: string) =>
      apiRequest(`/scenes/${sceneId}/regenerate`, { method: "POST", body: JSON.stringify({}) }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["job-scenes", activeJobId] });
      queryClient.invalidateQueries({ queryKey: ["job-renders", activeJobId] });
      queryClient.invalidateQueries({ queryKey: ["approvals"] });
    },
  });

  const approvalMutation = useMutation({
    mutationFn: ({ id, approved }: { id: string; approved: boolean }) =>
      apiRequest(`/approvals/${id}/${approved ? "approve" : "reject"}`, {
        method: "POST",
        body: JSON.stringify({}),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["approvals"] });
      queryClient.invalidateQueries({ queryKey: ["content-jobs"] });
    },
  });

  async function handleSceneUpload(sceneId: string, e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    const { accessToken, activeWorkspaceId } = useAuthStore.getState();
    const formData = new FormData();
    formData.append("file", file);
    await fetch(`/api/v1/scenes/${sceneId}/upload`, {
      method: "POST",
      headers: {
        ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
        ...(activeWorkspaceId ? { "X-Workspace-ID": activeWorkspaceId } : {}),
      },
      body: formData,
    });
    queryClient.invalidateQueries({ queryKey: ["job-scenes", activeJobId] });
    queryClient.invalidateQueries({ queryKey: ["job-renders", activeJobId] });
    queryClient.invalidateQueries({ queryKey: ["approvals"] });
  }

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-semibold text-white">Media Production & Approval Queue</h2>
        <p className="text-sm text-slate-400">
          Supervisor + 8 sub-agents (Voiceover, Image, Stock, AI Video, Viral EDL, FFmpeg Editor, Packaging,
          Shorts Repurposer) & QA Gatekeeper.
        </p>
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-2">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
            Content Jobs ({jobs.length})
          </h3>
          {jobs.map((job) => (
            <button
              key={job.id}
              type="button"
              onClick={() => setSelectedJobId(job.id)}
              className={`w-full rounded-xl border p-3.5 text-left text-xs transition ${
                activeJobId === job.id
                  ? "border-indigo-500 bg-slate-900"
                  : "border-slate-800 bg-slate-900/50 hover:border-slate-700"
              }`}
            >
              <div className="flex items-center justify-between gap-2">
                <span className="truncate font-medium text-white">{job.title}</span>
                <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] text-indigo-300">
                  {job.status}
                </span>
              </div>
              <div className="mt-1 text-[11px] text-slate-400">
                {job.stream_type} · {job.format}
              </div>
            </button>
          ))}
        </div>

        <div className="space-y-4 lg:col-span-2">
          {activeJobId && (
            <div className="flex items-center justify-between rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <div className="flex items-center gap-2 text-sm font-medium text-white">
                <Clapperboard className="h-4 w-4 text-indigo-400" />
                Run 8-Agent Media Production + QA
              </div>
              <button
                type="button"
                onClick={() => produceMutation.mutate(activeJobId)}
                disabled={produceMutation.isPending}
                className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-indigo-500 disabled:opacity-50"
              >
                <Film className="h-3.5 w-3.5" />
                {produceMutation.isPending ? "Producing..." : "Produce Video & Shorts"}
              </button>
            </div>
          )}

          {scenes.length > 0 && (
            <div className="space-y-2 rounded-xl border border-slate-800 bg-slate-900/50 p-4">
              <h4 className="text-xs font-semibold text-slate-300">Scenes ({scenes.length})</h4>
              {scenes.map((sc) => (
                <div
                  key={sc.id}
                  className="flex items-center justify-between gap-3 rounded-lg bg-slate-950 px-3 py-2 text-xs"
                >
                  <div className="min-w-0">
                    <span className="font-medium text-white">Scene {sc.scene_number}</span>
                    <span className="ml-2 rounded bg-slate-800 px-1.5 py-0.5 text-[10px] text-sky-300">
                      {sc.media_type}
                    </span>
                    <p className="mt-0.5 truncate text-slate-400">{sc.narration_text}</p>
                  </div>
                  <div className="flex shrink-0 items-center gap-1.5">
                    <label className="inline-flex cursor-pointer items-center gap-1 rounded border border-indigo-500/40 px-2 py-1 text-[11px] text-indigo-300 hover:bg-indigo-500/10">
                      <Upload className="h-3 w-3" /> Flow Clip
                      <input
                        type="file"
                        accept="video/*,image/*"
                        className="hidden"
                        onChange={(e) => handleSceneUpload(sc.id, e)}
                      />
                    </label>
                    <button
                      type="button"
                      onClick={() => regenSceneMutation.mutate(sc.id)}
                      className="inline-flex items-center gap-1 rounded border border-slate-700 px-2 py-1 text-[11px] text-slate-200 hover:bg-slate-800"
                    >
                      <RefreshCw className="h-3 w-3" /> Regen
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}

          {rendersData && rendersData.renders.length > 0 && (
            <div className="space-y-3 rounded-xl border border-slate-800 bg-slate-900/50 p-4 text-xs">
              {(() => {
                const latestRender = rendersData.renders[0];
                const renderAsset = rendersData.assets.find((a) => a.id === latestRender.output_asset_id);
                const thumbAsset = rendersData.assets.find((a) => a.asset_type === "thumbnail");
                const voAsset = rendersData.assets.find((a) => a.asset_type === "voiceover");
                const mode = String(latestRender.processing_log?.renderer_mode ?? "unknown");
                const isRealMp4 = mode === "ffmpeg_rendered_mp4";

                return (
                  <>
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="font-semibold text-white">
                        Render Output v{latestRender.render_version} ({latestRender.output_profile})
                      </div>
                      <span
                        className={`rounded px-2 py-0.5 text-[10px] font-medium ${
                          isRealMp4
                            ? "bg-emerald-500/15 text-emerald-300"
                            : "bg-amber-500/15 text-amber-300"
                        }`}
                      >
                        {mode}
                      </span>
                    </div>

                    {isRealMp4 && renderAsset?.preview_url && (
                      <div className="space-y-2">
                        <video
                          controls
                          src={renderAsset.preview_url}
                          className="max-h-72 w-full rounded-lg border border-slate-800 bg-black"
                        />
                        <a
                          href={renderAsset.preview_url}
                          download={`render_v${latestRender.render_version}.mp4`}
                          className="inline-block text-indigo-300 hover:underline"
                        >
                          Download MP4
                        </a>
                      </div>
                    )}

                    <div className="grid gap-3 sm:grid-cols-2">
                      {thumbAsset?.preview_url && thumbAsset.provider !== "stub_image" && (
                        <div>
                          <div className="mb-1 text-[11px] text-slate-400">Generated Thumbnail</div>
                          <img
                            src={thumbAsset.preview_url}
                            alt="Thumbnail preview"
                            className="h-28 w-full rounded-lg border border-slate-800 object-cover"
                          />
                        </div>
                      )}
                      {voAsset?.preview_url && voAsset.provider !== "stub_tts" && (
                        <div>
                          <div className="mb-1 text-[11px] text-slate-400">
                            Voiceover ({voAsset.provider})
                          </div>
                          <audio controls src={voAsset.preview_url} className="w-full" />
                        </div>
                      )}
                    </div>
                  </>
                );
              })()}
            </div>
          )}

          {pkg && (
            <div className="space-y-2 rounded-xl border border-slate-800 bg-slate-900/50 p-4 text-xs">
              <div className="font-semibold text-white">Packaging v{pkg.version_number}</div>
              <div className="text-slate-200">Title: {pkg.seo_title}</div>
              <div className="text-indigo-300">{pkg.hashtags.join(" ")}</div>
            </div>
          )}

          <div className="space-y-2 rounded-xl border border-slate-800 bg-slate-900/50 p-4">
            <h4 className="flex items-center gap-1.5 text-xs font-semibold text-slate-300">
              <ShieldCheck className="h-4 w-4 text-amber-400" /> Approvals Queue ({approvals.length})
            </h4>
            {approvals.map((app) => (
              <div
                key={app.id}
                className="flex items-center justify-between rounded-lg bg-slate-950 px-3 py-2 text-xs"
              >
                <div>
                  <span className="font-medium text-white">{app.content_version_ref}</span>
                  <span className="ml-2 text-slate-400">({app.decision})</span>
                </div>
                {app.decision === "PENDING" && (
                  <div className="flex gap-2">
                    <button
                      type="button"
                      onClick={() => approvalMutation.mutate({ id: app.id, approved: true })}
                      className="inline-flex items-center gap-1 rounded bg-emerald-600 px-2 py-1 text-[11px] text-white"
                    >
                      <CheckCircle2 className="h-3 w-3" /> Approve
                    </button>
                    <button
                      type="button"
                      onClick={() => approvalMutation.mutate({ id: app.id, approved: false })}
                      className="inline-flex items-center gap-1 rounded bg-red-600 px-2 py-1 text-[11px] text-white"
                    >
                      <XCircle className="h-3 w-3" /> Reject
                    </button>
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
