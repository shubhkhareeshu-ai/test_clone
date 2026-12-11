import { useAuthStore } from "../stores/authStore";
import type { ApiResponse, AuthTokens } from "../types/api";

const API_BASE = "/api/v1";

let refreshInFlight: Promise<string | null> | null = null;

async function refreshAccessToken(): Promise<string | null> {
  if (refreshInFlight) {
    return refreshInFlight;
  }
  const { refreshToken, setSession, clearSession } = useAuthStore.getState();
  if (!refreshToken) {
    clearSession();
    return null;
  }

  refreshInFlight = (async () => {
    try {
      const res = await fetch(`${API_BASE}/auth/refresh`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh_token: refreshToken }),
      });
      const body = await res.json();
      if (!res.ok || !body?.success) {
        clearSession();
        return null;
      }
      const data = (body as ApiResponse<AuthTokens>).data;
      setSession({
        accessToken: data.access_token,
        refreshToken: data.refresh_token,
        user: data.user,
        workspaces: data.workspaces,
      });
      return data.access_token;
    } catch {
      clearSession();
      return null;
    } finally {
      refreshInFlight = null;
    }
  })();

  return refreshInFlight;
}

export async function apiRequest<T>(path: string, init: RequestInit = {}): Promise<T> {
  const buildHeaders = (token: string | null, workspaceId: string | null) => {
    const headers = new Headers(init.headers);
    if (!(init.body instanceof FormData)) {
      headers.set("Content-Type", "application/json");
    }
    if (token) {
      headers.set("Authorization", `Bearer ${token}`);
    }
    if (workspaceId) {
      headers.set("X-Workspace-ID", workspaceId);
    }
    return headers;
  };

  const state = useAuthStore.getState();
  let res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: buildHeaders(state.accessToken, state.activeWorkspaceId),
  });

  if (res.status === 401 && !path.startsWith("/auth/")) {
    const nextToken = await refreshAccessToken();
    if (nextToken) {
      const nextState = useAuthStore.getState();
      res = await fetch(`${API_BASE}${path}`, {
        ...init,
        headers: buildHeaders(nextToken, nextState.activeWorkspaceId),
      });
    }
  }

  const body = await res.json();
  if (!res.ok || !body.success) {
    const msg = body?.error?.message ?? `Request failed (${res.status})`;
    throw new Error(msg);
  }
  return (body as ApiResponse<T>).data;
}
