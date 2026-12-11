import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ExternalLink, Link2, Send } from "lucide-react";
import { apiRequest } from "../../services/api";
import type { Channel, ConnectedAccount, ContentJob, PublishingRecordItem } from "../../types/api";

export function PublishingPage() {
  const queryClient = useQueryClient();
  const [channelId, setChannelId] = useState("");
  const [platform, setPlatform] = useState<"youtube" | "instagram">("youtube");
  const [extAccountId, setExtAccountId] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [accessToken, setAccessToken] = useState("");

  const { data: channels = [] } = useQuery({
    queryKey: ["channels"],
    queryFn: () => apiRequest<Channel[]>("/channels"),
  });

  const { data: accounts = [] } = useQuery({
    queryKey: ["accounts"],
    queryFn: () => apiRequest<ConnectedAccount[]>("/accounts"),
  });

  const { data: jobs = [] } = useQuery({
    queryKey: ["content-jobs"],
    queryFn: () => apiRequest<ContentJob[]>("/content"),
  });

  const { data: records = [] } = useQuery({
    queryKey: ["publishing-records"],
    queryFn: () => apiRequest<PublishingRecordItem[]>("/publishing"),
  });

  const activeChannelId = channelId || channels[0]?.id || "";

  const connectMutation = useMutation({
    mutationFn: () =>
      apiRequest("/accounts/connect", {
        method: "POST",
        body: JSON.stringify({
          channel_id: activeChannelId,
          platform,
          external_account_id: extAccountId,
          display_name: displayName || extAccountId,
          access_token: accessToken,
        }),
      }),
    onSuccess: () => {
      setExtAccountId("");
      setDisplayName("");
      setAccessToken("");
      queryClient.invalidateQueries({ queryKey: ["accounts"] });
    },
  });

  const publishMutation = useMutation({
    mutationFn: ({ jobId, accountId }: { jobId: string; accountId: string }) =>
      apiRequest(`/content/${jobId}/publish`, {
        method: "POST",
        body: JSON.stringify({
          connected_account_id: accountId,
          use_stub_transport: true,
          public_media_base_url: "https://media.example.com",
        }),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["publishing-records"] });
      queryClient.invalidateQueries({ queryKey: ["content-jobs"] });
      queryClient.invalidateQueries({ queryKey: ["accounts"] });
    },
  });

  function handleConnect(e: FormEvent) {
    e.preventDefault();
    if (!activeChannelId || !extAccountId || !accessToken) return;
    connectMutation.mutate();
  }

  const approvedJobs = jobs.filter((j) => j.status === "APPROVED");

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-semibold text-white">Multi-Platform Publishing (YouTube & Instagram)</h2>
        <p className="text-sm text-slate-400">
          Encrypted OAuth connections, quota tracking, version-locked publishing, and reconciliation.
        </p>
      </div>

      <form
        onSubmit={handleConnect}
        className="grid gap-3 rounded-xl border border-slate-800 bg-slate-900/60 p-5 md:grid-cols-5"
      >
        <select
          value={activeChannelId}
          onChange={(e) => setChannelId(e.target.value)}
          className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
        >
          {channels.map((ch) => (
            <option key={ch.id} value={ch.id}>
              {ch.name}
            </option>
          ))}
        </select>
        <select
          value={platform}
          onChange={(e) => setPlatform(e.target.value as "youtube" | "instagram")}
          className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
        >
          <option value="youtube">YouTube</option>
          <option value="instagram">Instagram Professional</option>
        </select>
        <input
          type="text"
          placeholder="Account ID (UC... / IG User ID)"
          value={extAccountId}
          onChange={(e) => setExtAccountId(e.target.value)}
          required
          className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
        />
        <input
          type="password"
          placeholder="OAuth Access Token"
          value={accessToken}
          onChange={(e) => setAccessToken(e.target.value)}
          required
          className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
        />
        <button
          type="submit"
          disabled={!activeChannelId || connectMutation.isPending}
          className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-2 text-xs font-medium text-white hover:bg-indigo-500"
        >
          <Link2 className="h-3.5 w-3.5" /> Connect Account
        </button>
      </form>

      <div className="grid gap-6 lg:grid-cols-2">
        <div className="space-y-3">
          <h3 className="text-sm font-semibold text-slate-300">
            Connected Accounts ({accounts.length}) & Approved Jobs ({approvedJobs.length})
          </h3>
          {accounts.map((acc) => (
            <div
              key={acc.id}
              className="rounded-xl border border-slate-800 bg-slate-900/50 p-4 text-xs"
            >
              <div className="flex items-center justify-between">
                <span className="font-semibold text-white">
                  {acc.display_name} ({acc.platform})
                </span>
                <span className="text-slate-400">Quota used: {acc.daily_quota_used}</span>
              </div>
              {approvedJobs.length > 0 && (
                <div className="mt-3 space-y-1.5 border-t border-slate-800 pt-2">
                  {approvedJobs.map((job) => (
                    <div key={job.id} className="flex items-center justify-between gap-2">
                      <span className="truncate text-slate-300">
                        {job.title} ({job.format})
                      </span>
                      <button
                        type="button"
                        onClick={() => publishMutation.mutate({ jobId: job.id, accountId: acc.id })}
                        className="inline-flex shrink-0 items-center gap-1 rounded bg-emerald-600 px-2.5 py-1 text-[11px] font-medium text-white hover:bg-emerald-500"
                      >
                        <Send className="h-3 w-3" /> Publish
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </div>
          ))}
        </div>

        <div className="space-y-3">
          <h3 className="text-sm font-semibold text-slate-300">Publishing History ({records.length})</h3>
          {records.map((rec) => (
            <div
              key={rec.id}
              className="space-y-1 rounded-xl border border-slate-800 bg-slate-900/50 p-4 text-xs"
            >
              <div className="flex items-center justify-between">
                <span className="font-semibold uppercase text-indigo-300">{rec.platform}</span>
                <span className="rounded-full bg-emerald-500/15 px-2 py-0.5 text-[11px] text-emerald-300">
                  {rec.status}
                </span>
              </div>
              <div className="text-slate-300">Version: {rec.content_version_ref}</div>
              {rec.permalink && (
                <a
                  href={rec.permalink}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 text-sky-400 hover:underline"
                >
                  {rec.permalink} <ExternalLink className="h-3 w-3" />
                </a>
              )}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
