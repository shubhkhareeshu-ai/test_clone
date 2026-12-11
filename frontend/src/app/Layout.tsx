import { Link, Outlet, useLocation } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  AlertTriangle,
  BarChart3,
  Brain,
  Clapperboard,
  Cpu,
  GitBranch,
  Globe,
  LogOut,
  Send,
  Sparkles,
  Tv,
} from "lucide-react";
import { apiRequest } from "../services/api";
import { useAuthStore } from "../stores/authStore";
import type { ReadinessReport } from "../types/api";

const NAV_ITEMS = [
  { to: "/", label: "Channels & Brand DNA", icon: Tv },
  { to: "/studio", label: "Concept Studio", icon: Sparkles },
  { to: "/production", label: "Media & Approvals", icon: Clapperboard },
  { to: "/publishing", label: "Publishing", icon: Send },
  { to: "/analytics", label: "Analytics & Diagnosis", icon: BarChart3 },
  { to: "/learning", label: "Learning & Memory", icon: Brain },
  { to: "/intelligence", label: "Intelligence & Knowledge", icon: Globe },
  { to: "/workflows", label: "Workflow Engine", icon: GitBranch },
  { to: "/providers", label: "Provider Registry", icon: Cpu },
];

export function Layout() {
  const { pathname } = useLocation();
  const { user, workspaces, activeWorkspaceId, setActiveWorkspaceId, clearSession } = useAuthStore();

  const { data: readiness } = useQuery({
    queryKey: ["provider-readiness", activeWorkspaceId],
    queryFn: () => apiRequest<ReadinessReport>("/providers/readiness"),
    refetchInterval: 15000,
  });

  const errorAlerts = (readiness?.alerts ?? []).filter((a) => a.severity === "error");
  const warnAlerts = (readiness?.alerts ?? []).filter((a) => a.severity === "warning");

  return (
    <div className="flex min-h-screen bg-slate-950 text-slate-100">
      <aside className="flex w-64 flex-col border-r border-slate-800 bg-slate-900/50 p-4">
        <div className="mb-6 flex items-center gap-2.5 px-2">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-indigo-600 text-white">
            <Sparkles className="h-4 w-4" />
          </div>
          <div className="text-sm font-semibold leading-tight text-white">
            AI Media Studio
            <span className="block text-[11px] font-normal text-slate-400">Phase 1 + 2 Complete</span>
          </div>
        </div>

        <div className="mb-5">
          <label className="mb-1 block px-2 text-[11px] font-medium uppercase tracking-wider text-slate-500">
            Workspace
          </label>
          <select
            value={activeWorkspaceId ?? ""}
            onChange={(e) => setActiveWorkspaceId(e.target.value)}
            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white"
          >
            {workspaces.map((ws) => (
              <option key={ws.id} value={ws.id}>
                {ws.name} ({ws.role})
              </option>
            ))}
          </select>
        </div>

        <nav className="flex-1 space-y-1">
          {NAV_ITEMS.map(({ to, label, icon: Icon }) => {
            const active = pathname === to;
            return (
              <Link
                key={to}
                to={to}
                className={`flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium transition ${
                  active
                    ? "bg-indigo-600/20 text-indigo-300"
                    : "text-slate-400 hover:bg-slate-800/60 hover:text-white"
                }`}
              >
                <Icon className="h-4 w-4" />
                {label}
              </Link>
            );
          })}
        </nav>

        <div className="border-t border-slate-800 pt-3">
          <div className="mb-2 truncate px-2 text-xs text-slate-400">{user?.email}</div>
          <button
            type="button"
            onClick={clearSession}
            className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-xs font-medium text-slate-400 hover:bg-slate-800 hover:text-white"
          >
            <LogOut className="h-3.5 w-3.5" /> Sign Out
          </button>
        </div>
      </aside>

      <main className="flex-1 p-8">
        <div className="mx-auto max-w-6xl space-y-6">
          {(errorAlerts.length > 0 || warnAlerts.length > 0) && (
            <div
              className={`rounded-xl border px-4 py-3 text-xs ${
                errorAlerts.length > 0
                  ? "border-red-500/40 bg-red-500/10 text-red-200"
                  : "border-amber-500/30 bg-amber-500/10 text-amber-200"
              }`}
            >
              <div className="flex items-center justify-between gap-2 font-semibold">
                <span className="inline-flex items-center gap-1.5">
                  <AlertTriangle className="h-4 w-4" />
                  Pipeline Readiness Alert ({errorAlerts.length} missing, {warnAlerts.length} warnings)
                </span>
                <Link to="/providers" className="underline hover:text-white">
                  Configure Providers
                </Link>
              </div>
              <ul className="mt-1.5 list-disc space-y-0.5 pl-5">
                {(readiness?.alerts ?? []).map((a) => (
                  <li key={a.code}>{a.message}</li>
                ))}
              </ul>
            </div>
          )}
          <Outlet />
        </div>
      </main>
    </div>
  );
}
