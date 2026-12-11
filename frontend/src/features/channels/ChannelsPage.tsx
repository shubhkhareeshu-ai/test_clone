import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, RefreshCw, ShieldCheck, Tv } from "lucide-react";
import { apiRequest } from "../../services/api";
import type { BrandDnaVersion, Channel } from "../../types/api";

export function ChannelsPage() {
  const queryClient = useQueryClient();
  const [name, setName] = useState("");
  const [genre, setGenre] = useState("");
  const [longformPolicy, setLongformPolicy] = useState<"approval_required" | "autopilot">("approval_required");
  const [shortsPolicy, setShortsPolicy] = useState<"approval_required" | "autopilot">("autopilot");
  const [selectedChannelId, setSelectedChannelId] = useState<string | null>(null);
  const [newGenre, setNewGenre] = useState("");

  const { data: channels = [], isLoading } = useQuery({
    queryKey: ["channels"],
    queryFn: () => apiRequest<Channel[]>("/channels"),
  });

  const { data: dnaHistory = [] } = useQuery({
    queryKey: ["brand-dna-versions", selectedChannelId],
    queryFn: () => apiRequest<BrandDnaVersion[]>(`/channels/${selectedChannelId}/brand-dna/versions`),
    enabled: Boolean(selectedChannelId),
  });

  const createMutation = useMutation({
    mutationFn: () =>
      apiRequest<Channel>("/channels", {
        method: "POST",
        body: JSON.stringify({
          name,
          current_genre: genre,
          approval_policies: {
            longform_5m: longformPolicy,
            derived_short: shortsPolicy,
            standalone_short: shortsPolicy,
          },
        }),
      }),
    onSuccess: (created) => {
      setName("");
      setGenre("");
      setSelectedChannelId(created.id);
      queryClient.invalidateQueries({ queryKey: ["channels"] });
    },
  });

  const genreSwitchMutation = useMutation({
    mutationFn: ({ channelId, targetGenre }: { channelId: string; targetGenre: string }) =>
      apiRequest<BrandDnaVersion>(`/channels/${channelId}/genre-switch`, {
        method: "POST",
        body: JSON.stringify({
          new_genre: targetGenre,
          retain_style_memory: true,
        }),
      }),
    onSuccess: () => {
      setNewGenre("");
      queryClient.invalidateQueries({ queryKey: ["channels"] });
      queryClient.invalidateQueries({ queryKey: ["brand-dna-versions", selectedChannelId] });
    },
  });

  function handleCreate(e: FormEvent) {
    e.preventDefault();
    if (!name.trim() || !genre.trim()) return;
    createMutation.mutate();
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-xl font-semibold text-white">Channels & Brand DNA</h2>
          <p className="text-sm text-slate-400">
            Configure multi-channel YouTube + Instagram profiles, genres, and per-stream approval policies.
          </p>
        </div>
      </div>

      <form
        onSubmit={handleCreate}
        className="grid gap-4 rounded-xl border border-slate-800 bg-slate-900/60 p-5 md:grid-cols-5"
      >
        <input
          type="text"
          placeholder="Channel Name (e.g. Tech Explained)"
          value={name}
          onChange={(e) => setName(e.target.value)}
          required
          className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-indigo-500 focus:outline-none md:col-span-2"
        />
        <input
          type="text"
          placeholder="Genre / Topic (e.g. AI & Deep Tech)"
          value={genre}
          onChange={(e) => setGenre(e.target.value)}
          required
          className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-indigo-500 focus:outline-none"
        />
        <div className="flex items-center gap-2 text-xs text-slate-300">
          <select
            value={longformPolicy}
            onChange={(e) => setLongformPolicy(e.target.value as "approval_required" | "autopilot")}
            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2 py-2 text-xs text-white"
            title="5-min Long-form Policy"
          >
            <option value="approval_required">5m: Approval</option>
            <option value="autopilot">5m: Autopilot</option>
          </select>
          <select
            value={shortsPolicy}
            onChange={(e) => setShortsPolicy(e.target.value as "approval_required" | "autopilot")}
            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2 py-2 text-xs text-white"
            title="Shorts/Reels Policy"
          >
            <option value="autopilot">Shorts: Autopilot</option>
            <option value="approval_required">Shorts: Approval</option>
          </select>
        </div>
        <button
          type="submit"
          disabled={createMutation.isPending}
          className="flex items-center justify-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-500 disabled:opacity-50"
        >
          <Plus className="h-4 w-4" /> Add Channel
        </button>
      </form>

      {isLoading ? (
        <div className="text-sm text-slate-400">Loading channels...</div>
      ) : channels.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-800 p-10 text-center text-sm text-slate-400">
          No channels created yet. Add your first YouTube + Instagram channel above.
        </div>
      ) : (
        <div className="grid gap-4 lg:grid-cols-2">
          {channels.map((ch) => {
            const isSelected = selectedChannelId === ch.id;
            return (
              <div
                key={ch.id}
                onClick={() => setSelectedChannelId(ch.id)}
                className={`cursor-pointer rounded-xl border p-5 transition ${
                  isSelected
                    ? "border-indigo-500 bg-slate-900"
                    : "border-slate-800 bg-slate-900/50 hover:border-slate-700"
                }`}
              >
                <div className="flex items-start justify-between">
                  <div className="flex items-center gap-3">
                    <div className="rounded-lg bg-indigo-500/15 p-2 text-indigo-400">
                      <Tv className="h-5 w-5" />
                    </div>
                    <div>
                      <h3 className="font-semibold text-white">{ch.name}</h3>
                      <p className="text-xs text-indigo-300">Genre: {ch.current_genre}</p>
                    </div>
                  </div>
                  <span className="rounded-full bg-emerald-500/15 px-2.5 py-0.5 text-xs font-medium text-emerald-300">
                    {ch.status}
                  </span>
                </div>

                <div className="mt-4 flex flex-wrap gap-2 text-xs">
                  <span className="inline-flex items-center gap-1 rounded-md bg-slate-800 px-2 py-1 text-slate-300">
                    <ShieldCheck className="h-3.5 w-3.5 text-amber-400" />
                    5-min: {ch.approval_policies.longform_5m}
                  </span>
                  <span className="rounded-md bg-slate-800 px-2 py-1 text-slate-300">
                    Derived Shorts: {ch.approval_policies.derived_short}
                  </span>
                  <span className="rounded-md bg-slate-800 px-2 py-1 text-slate-300">
                    Daily Cap: ${ch.daily_budget_usd}
                  </span>
                </div>

                {isSelected && (
                  <div
                    className="mt-4 space-y-3 border-t border-slate-800 pt-4"
                    onClick={(e) => e.stopPropagation()}
                  >
                    <div className="flex gap-2">
                      <input
                        type="text"
                        placeholder="Switch genre mid-flight..."
                        value={newGenre}
                        onChange={(e) => setNewGenre(e.target.value)}
                        className="flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white focus:border-indigo-500 focus:outline-none"
                      />
                      <button
                        type="button"
                        disabled={!newGenre.trim() || genreSwitchMutation.isPending}
                        onClick={() =>
                          genreSwitchMutation.mutate({ channelId: ch.id, targetGenre: newGenre.trim() })
                        }
                        className="inline-flex items-center gap-1 rounded-lg bg-slate-800 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-700 disabled:opacity-50"
                      >
                        <RefreshCw className="h-3.5 w-3.5" /> Switch Genre
                      </button>
                    </div>

                    <div className="space-y-1">
                      <div className="text-xs font-medium text-slate-400">Brand DNA Version History</div>
                      {dnaHistory.map((ver) => (
                        <div
                          key={ver.id}
                          className="flex items-center justify-between rounded-md bg-slate-950 px-3 py-1.5 text-xs"
                        >
                          <span className="text-slate-200">
                            v{ver.version_number} — {ver.genre_topic}
                          </span>
                          <span className="text-slate-500">
                            {new Date(ver.effective_from).toLocaleDateString()}
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
