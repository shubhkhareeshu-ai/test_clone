import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  CheckCircle2,
  Container,
  Cpu,
  Database,
  DollarSign,
  HardDrive,
  KeyRound,
  Play,
  RefreshCw,
} from "lucide-react";
import { apiRequest } from "../../services/api";
import type {
  DockerConnectResponse,
  InfrastructureStatus,
  ProviderConfig,
  ProviderTestAllResponse,
  ProviderTestResult,
  ProviderUsageResponse,
  ReadinessReport,
} from "../../types/api";

export function ProvidersPage() {
  const queryClient = useQueryClient();
  const [editingId, setEditingId] = useState<string | null>(null);
  const [apiKeyInput, setApiKeyInput] = useState("");
  const [baseUrlInput, setBaseUrlInput] = useState("");
  const [modelInput, setModelInput] = useState("");
  const [dockerError, setDockerError] = useState<string | null>(null);
  const [dockerSuccess, setDockerSuccess] = useState<string | null>(null);
  const [testResults, setTestResults] = useState<Record<string, ProviderTestResult>>({});
  const [testingId, setTestingId] = useState<string | null>(null);

  const {
    data: providers = [],
    isLoading,
    error: providersError,
  } = useQuery({
    queryKey: ["providers"],
    queryFn: () => apiRequest<ProviderConfig[]>("/providers"),
  });

  const { data: readiness } = useQuery({
    queryKey: ["provider-readiness"],
    queryFn: () => apiRequest<ReadinessReport>("/providers/readiness"),
  });

  const {
    data: infraStatus,
    isLoading: infraLoading,
    error: infraLoadError,
    refetch: refetchInfra,
  } = useQuery({
    queryKey: ["infrastructure-status"],
    queryFn: () => apiRequest<InfrastructureStatus>("/infrastructure/status"),
    staleTime: 15000,
  });

  const connectDockerMutation = useMutation({
    mutationFn: () =>
      apiRequest<DockerConnectResponse>("/infrastructure/docker/connect", {
        method: "POST",
        body: JSON.stringify({}),
      }),
    onMutate: () => {
      setDockerError(null);
      setDockerSuccess(null);
    },
    onSuccess: (res) => {
      setDockerSuccess(
        `Docker connected! PostgreSQL ${res.migrations_applied ? "(migrations applied)" : ""}, Redis: ${
          res.redis_ready ? "OK" : "Offline"
        }, MinIO: ${res.minio_ready ? "OK" : "Offline"}`
      );
      queryClient.invalidateQueries({ queryKey: ["infrastructure-status"] });
      queryClient.invalidateQueries({ queryKey: ["providers"] });
      queryClient.invalidateQueries({ queryKey: ["provider-readiness"] });
    },
    onError: (err) => {
      setDockerError(err instanceof Error ? err.message : "Failed to connect Docker services");
    },
  });

  const localModeMutation = useMutation({
    mutationFn: () =>
      apiRequest("/infrastructure/docker/local-mode", {
        method: "POST",
        body: JSON.stringify({ stop_containers: false }),
      }),
    onMutate: () => {
      setDockerError(null);
      setDockerSuccess(null);
    },
    onSuccess: () => {
      setDockerSuccess("Switched back to Local SQLite + Local File Storage mode.");
      queryClient.invalidateQueries({ queryKey: ["infrastructure-status"] });
      queryClient.invalidateQueries({ queryKey: ["providers"] });
      queryClient.invalidateQueries({ queryKey: ["provider-readiness"] });
    },
    onError: (err) => {
      setDockerError(err instanceof Error ? err.message : "Failed to switch to local mode");
    },
  });

  const { data: usage } = useQuery({
    queryKey: ["provider-usage"],
    queryFn: () => apiRequest<ProviderUsageResponse>("/providers/usage"),
  });

  const toggleMutation = useMutation({
    mutationFn: ({ providerId, isEnabled }: { providerId: string; isEnabled: boolean }) =>
      apiRequest<ProviderConfig>(`/providers/${providerId}/toggle`, {
        method: "PATCH",
        body: JSON.stringify({ is_enabled: isEnabled }),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["providers"] });
      queryClient.invalidateQueries({ queryKey: ["provider-readiness"] });
    },
  });

  const configureMutation = useMutation({
    mutationFn: ({
      providerId,
      apiKey,
      baseUrl,
      modelOrVersion,
      configured,
    }: {
      providerId: string;
      apiKey?: string;
      baseUrl?: string;
      modelOrVersion?: string;
      configured?: boolean;
    }) =>
      apiRequest(`/providers/${providerId}/configure`, {
        method: "PATCH",
        body: JSON.stringify({
          api_key: apiKey || undefined,
          base_url: baseUrl || undefined,
          model_or_version: modelOrVersion || undefined,
          configured,
          is_enabled: true,
        }),
      }),
    onSuccess: () => {
      setEditingId(null);
      setApiKeyInput("");
      setBaseUrlInput("");
      setModelInput("");
      queryClient.invalidateQueries({ queryKey: ["providers"] });
      queryClient.invalidateQueries({ queryKey: ["provider-readiness"] });
    },
  });

  const testOneMutation = useMutation({
    mutationFn: (providerId: string) =>
      apiRequest<ProviderTestResult>(`/providers/${providerId}/test`, { method: "POST" }),
    onMutate: (providerId) => setTestingId(providerId),
    onSuccess: (res) => {
      setTestResults((prev) => ({ ...prev, [res.provider_id]: res }));
    },
    onSettled: () => setTestingId(null),
  });

  const testAllMutation = useMutation({
    mutationFn: () => apiRequest<ProviderTestAllResponse>("/providers/test-all", { method: "POST" }),
    onSuccess: (res) => {
      const next: Record<string, ProviderTestResult> = {};
      for (const item of res.results) {
        next[item.provider_id] = item;
      }
      setTestResults((prev) => ({ ...prev, ...next }));
    },
  });

  const usageByProvider = new Map((usage?.summary ?? []).map((s) => [s.provider_id, s]));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-xl font-semibold text-white">Pluggable AI & Open-Source Providers</h2>
          <p className="text-sm text-slate-400">
            Use any combination of free open-source models (Ollama, Groq, Edge-TTS, Pixabay, Wikimedia, ComfyUI)
            or Cloud APIs. Unconfigured providers are ignored automatically.
          </p>
        </div>
        <button
          type="button"
          disabled={testAllMutation.isPending}
          onClick={() => testAllMutation.mutate()}
          className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-indigo-500 disabled:opacity-50"
        >
          <Play className="h-3.5 w-3.5" />
          {testAllMutation.isPending ? "Testing Ready Providers..." : "Test All Ready Keys"}
        </button>
      </div>

      {testAllMutation.data && (
        <div className="rounded-xl border border-indigo-500/30 bg-indigo-500/10 px-4 py-2.5 text-xs text-indigo-100">
          Tested {testAllMutation.data.tested_count} configured provider(s):{" "}
          <span className="font-semibold text-emerald-300">{testAllMutation.data.working_count} working</span>
          {" · "}
          <span className="font-semibold text-rose-300">{testAllMutation.data.failed_count} failed</span>
        </div>
      )}

      {infraLoading && !infraStatus && (
        <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-4 text-xs text-slate-400">
          Checking Docker, PostgreSQL, Redis, and MinIO status...
        </div>
      )}

      {infraLoadError && !infraStatus && (
        <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-4 text-xs text-rose-200">
          Infrastructure check failed:{" "}
          {infraLoadError instanceof Error ? infraLoadError.message : "Unknown error"}
        </div>
      )}

      {infraStatus && (
        <div className="space-y-3 rounded-xl border border-slate-800 bg-slate-900/70 p-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2.5">
              <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-sky-500/15 text-sky-400">
                <Container className="h-4 w-4" />
              </div>
              <div>
                <h3 className="text-sm font-semibold text-white">Docker & Core Infrastructure</h3>
                <p className="text-xs text-slate-400">
                  Keep Docker Desktop running on Windows and connect PostgreSQL + Redis + MinIO in one click.
                </p>
              </div>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={() => refetchInfra()}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-800"
              >
                <RefreshCw className="h-3.5 w-3.5" /> Check Status
              </button>
              {infraStatus.database.mode === "postgresql" && (
                <button
                  type="button"
                  disabled={localModeMutation.isPending}
                  onClick={() => localModeMutation.mutate()}
                  className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs font-medium text-slate-300 hover:bg-slate-800 disabled:opacity-50"
                >
                  {localModeMutation.isPending ? "Switching..." : "Use Local SQLite"}
                </button>
              )}
              <button
                type="button"
                disabled={connectDockerMutation.isPending}
                onClick={() => connectDockerMutation.mutate()}
                className="inline-flex items-center gap-1.5 rounded-lg bg-sky-600 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-sky-500 disabled:opacity-50"
              >
                <Container className="h-3.5 w-3.5" />
                {connectDockerMutation.isPending
                  ? "Starting & Migrating..."
                  : infraStatus.database.mode === "postgresql"
                    ? "Reconnect / Sync Docker"
                    : "Connect Docker (Postgres + Redis + MinIO)"}
              </button>
            </div>
          </div>

          {dockerError && (
            <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs text-rose-200">
              {dockerError}
            </div>
          )}
          {dockerSuccess && (
            <div className="rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-3 py-2 text-xs text-emerald-200">
              {dockerSuccess}
            </div>
          )}

          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <div className="rounded-lg bg-slate-950 p-3 text-xs">
              <div className="flex items-center justify-between">
                <span className="font-semibold text-slate-300">DOCKER DESKTOP</span>
                {infraStatus.docker.daemon_running ? (
                  <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />
                ) : (
                  <AlertTriangle className="h-3.5 w-3.5 text-amber-400" />
                )}
              </div>
              <div className="mt-1 text-[11px] text-slate-400">
                {infraStatus.docker.daemon_running
                  ? `Running (v${infraStatus.docker.server_version ?? "ok"})`
                  : infraStatus.docker.cli_installed
                    ? "Installed, engine stopped"
                    : "Not installed on PC"}
              </div>
            </div>

            <div className="rounded-lg bg-slate-950 p-3 text-xs">
              <div className="flex items-center justify-between">
                <span className="inline-flex items-center gap-1 font-semibold text-slate-300">
                  <Database className="h-3 w-3" /> DATABASE
                </span>
                {infraStatus.database.connected ? (
                  <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />
                ) : (
                  <AlertTriangle className="h-3.5 w-3.5 text-rose-400" />
                )}
              </div>
              <div className="mt-1 truncate text-[11px] text-slate-400">
                {infraStatus.database.mode.toUpperCase()} · {infraStatus.database.connected ? "Connected" : "Error"}
              </div>
            </div>

            <div className="rounded-lg bg-slate-950 p-3 text-xs">
              <div className="flex items-center justify-between">
                <span className="font-semibold text-slate-300">REDIS</span>
                {infraStatus.redis.connected ? (
                  <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />
                ) : (
                  <AlertTriangle className="h-3.5 w-3.5 text-amber-400" />
                )}
              </div>
              <div className="mt-1 truncate text-[11px] text-slate-400">
                {infraStatus.redis.connected
                  ? `Connected (${infraStatus.redis.latency_ms ?? 0} ms)`
                  : "Offline (using DB queue)"}
              </div>
            </div>

            <div className="rounded-lg bg-slate-950 p-3 text-xs">
              <div className="flex items-center justify-between">
                <span className="inline-flex items-center gap-1 font-semibold text-slate-300">
                  <HardDrive className="h-3 w-3" /> OBJECT STORAGE
                </span>
                {infraStatus.storage.mode === "minio" && infraStatus.storage.minio_connected ? (
                  <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />
                ) : (
                  <CheckCircle2 className="h-3.5 w-3.5 text-sky-400" />
                )}
              </div>
              <div className="mt-1 truncate text-[11px] text-slate-400">
                {infraStatus.storage.mode === "minio"
                  ? `MinIO (${infraStatus.storage.bucket})`
                  : "Local filesystem fallback"}
              </div>
            </div>
          </div>
        </div>
      )}

      {readiness && (
        <div className="grid gap-3 rounded-xl border border-slate-800 bg-slate-900/60 p-4 sm:grid-cols-3 lg:grid-cols-6">
          {Object.entries(readiness.capabilities).map(([cap, info]) => (
            <div key={cap} className="rounded-lg bg-slate-950 p-3 text-xs">
              <div className="flex items-center justify-between">
                <span className="font-semibold uppercase text-slate-300">{cap}</span>
                {info.status === "READY" ? (
                  <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />
                ) : (
                  <AlertTriangle className="h-3.5 w-3.5 text-amber-400" />
                )}
              </div>
              <div className="mt-1 truncate text-[11px] text-slate-400">
                {info.active_providers.length > 0 ? info.active_providers.join(", ") : "None active"}
              </div>
            </div>
          ))}
        </div>
      )}

      {providersError && (
        <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-4 text-xs text-rose-200">
          Could not load providers:{" "}
          {providersError instanceof Error ? providersError.message : "Session expired"}
        </div>
      )}

      {isLoading ? (
        <div className="text-sm text-slate-400">Loading provider registry...</div>
      ) : (
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          {providers.map((p) => {
            const stats = usageByProvider.get(p.provider_id);
            const isFree =
              Boolean(p.capabilities?.open_source) ||
              Boolean(p.capabilities?.free_tier) ||
              Boolean(p.capabilities?.zero_key);
            const isLocal = Boolean(p.capabilities?.local);
            return (
              <div
                key={p.id}
                className="flex flex-col justify-between rounded-xl border border-slate-800 bg-slate-900/60 p-5"
              >
                <div>
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-1.5">
                      <span className="rounded-md bg-indigo-500/15 px-2 py-0.5 text-xs font-medium uppercase text-indigo-300">
                        {p.provider_type}
                      </span>
                      {isFree && (
                        <span className="rounded-md bg-emerald-500/15 px-2 py-0.5 text-[10px] font-medium text-emerald-300">
                          $0 / Open
                        </span>
                      )}
                    </div>
                    <span
                      className={`text-xs font-medium ${
                        !p.is_enabled
                          ? "text-slate-500"
                          : p.is_configured
                            ? "text-emerald-400"
                            : "text-amber-400"
                      }`}
                    >
                      {!p.is_enabled ? "Disabled" : p.is_configured ? "Ready" : "Ignored"}
                    </span>
                  </div>
                  <div className="mt-3 flex items-center gap-2">
                    <Cpu className="h-4 w-4 text-slate-400" />
                    <h3 className="font-semibold text-white">{p.provider_id}</h3>
                  </div>
                  <p className="mt-1 text-xs text-slate-400">Model: {p.model_or_version}</p>
                  {p.configuration_status && (
                    <p className="mt-1 text-[11px] text-slate-500">{p.configuration_status}</p>
                  )}
                  {stats && (
                    <div className="mt-3 flex items-center gap-1.5 rounded-md bg-slate-950 px-2.5 py-1.5 text-xs text-slate-300">
                      <DollarSign className="h-3.5 w-3.5 text-emerald-400" />
                      {stats.calls} calls · ${stats.estimated_cost_usd.toFixed(4)}
                    </div>
                  )}

                  {testResults[p.provider_id] && (
                    <div
                      className={`mt-3 rounded-lg border px-2.5 py-2 text-[11px] ${
                        testResults[p.provider_id].ok
                          ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-200"
                          : "border-rose-500/40 bg-rose-500/10 text-rose-200"
                      }`}
                    >
                      <div className="font-semibold">
                        {testResults[p.provider_id].status}
                        {testResults[p.provider_id].latency_ms > 0
                          ? ` (${testResults[p.provider_id].latency_ms} ms)`
                          : ""}
                      </div>
                      <div className="mt-0.5 break-words opacity-90">
                        {testResults[p.provider_id].sample_preview || testResults[p.provider_id].detail}
                      </div>
                    </div>
                  )}

                  {editingId === p.provider_id && (
                    <div className="mt-3 space-y-2 rounded-lg border border-slate-800 bg-slate-950 p-3">
                      {isLocal ? (
                        <input
                          type="text"
                          placeholder={
                            p.provider_id.startsWith("comfyui")
                              ? "ComfyUI URL (e.g. http://127.0.0.1:8188)"
                              : "Local URL (e.g. http://localhost:11434)"
                          }
                          value={baseUrlInput}
                          onChange={(e) => setBaseUrlInput(e.target.value)}
                          className="w-full rounded border border-slate-700 bg-slate-900 px-2 py-1 text-xs text-white"
                        />
                      ) : (
                        <input
                          type="password"
                          placeholder="Paste API Key"
                          value={apiKeyInput}
                          onChange={(e) => setApiKeyInput(e.target.value)}
                          className="w-full rounded border border-slate-700 bg-slate-900 px-2 py-1 text-xs text-white"
                        />
                      )}
                      <input
                        type="text"
                        placeholder={`Model (${p.model_or_version})`}
                        value={modelInput}
                        onChange={(e) => setModelInput(e.target.value)}
                        className="w-full rounded border border-slate-700 bg-slate-900 px-2 py-1 text-xs text-white"
                      />
                      <div className="flex gap-2">
                        <button
                          type="button"
                          onClick={() =>
                            configureMutation.mutate({
                              providerId: p.provider_id,
                              apiKey: apiKeyInput,
                              baseUrl: baseUrlInput,
                              modelOrVersion: modelInput,
                              configured: true,
                            })
                          }
                          className="rounded bg-indigo-600 px-2.5 py-1 text-[11px] font-medium text-white"
                        >
                          Save & Activate
                        </button>
                        <button
                          type="button"
                          onClick={() => setEditingId(null)}
                          className="rounded border border-slate-700 px-2 py-1 text-[11px] text-slate-400"
                        >
                          Cancel
                        </button>
                      </div>
                    </div>
                  )}
                </div>

                <div className="mt-4 flex items-center justify-between gap-2 border-t border-slate-800 pt-3">
                  <div className="flex items-center gap-3">
                    <button
                      type="button"
                      onClick={() => {
                        if (editingId === p.provider_id) {
                          setEditingId(null);
                        } else {
                          setEditingId(p.provider_id);
                          setModelInput(p.model_or_version);
                          setBaseUrlInput(String(p.capabilities?.base_url ?? ""));
                          setApiKeyInput("");
                        }
                      }}
                      className="inline-flex items-center gap-1 text-xs text-indigo-300 hover:underline"
                    >
                      <KeyRound className="h-3 w-3" /> Configure
                    </button>
                    <button
                      type="button"
                      disabled={testingId === p.provider_id}
                      onClick={() => testOneMutation.mutate(p.provider_id)}
                      className="inline-flex items-center gap-1 text-xs text-emerald-300 hover:underline disabled:opacity-50"
                    >
                      <Play className="h-3 w-3" />
                      {testingId === p.provider_id ? "Testing..." : "Test"}
                    </button>
                  </div>
                  <button
                    type="button"
                    onClick={() =>
                      toggleMutation.mutate({ providerId: p.provider_id, isEnabled: !p.is_enabled })
                    }
                    className="rounded-lg border border-slate-700 px-3 py-1 text-xs font-medium text-slate-200 hover:bg-slate-800"
                  >
                    {p.is_enabled ? "Disable" : "Enable"}
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
