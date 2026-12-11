import { create } from "zustand";
import { persist } from "zustand/middleware";
import type { User, Workspace } from "../types/api";

interface AuthState {
  accessToken: string | null;
  refreshToken: string | null;
  user: User | null;
  workspaces: Workspace[];
  activeWorkspaceId: string | null;
  setSession: (payload: {
    accessToken: string;
    refreshToken: string;
    user: User;
    workspaces: Workspace[];
  }) => void;
  setActiveWorkspaceId: (id: string) => void;
  clearSession: () => void;
}

export const useAuthStore = create<AuthState>()(
  persist(
    (set) => ({
      accessToken: null,
      refreshToken: null,
      user: null,
      workspaces: [],
      activeWorkspaceId: null,
      setSession: ({ accessToken, refreshToken, user, workspaces }) =>
        set((state) => ({
          accessToken,
          refreshToken,
          user,
          workspaces,
          activeWorkspaceId:
            state.activeWorkspaceId && workspaces.some((w) => w.id === state.activeWorkspaceId)
              ? state.activeWorkspaceId
              : (workspaces[0]?.id ?? null),
        })),
      setActiveWorkspaceId: (id) => set({ activeWorkspaceId: id }),
      clearSession: () =>
        set({
          accessToken: null,
          refreshToken: null,
          user: null,
          workspaces: [],
          activeWorkspaceId: null,
        }),
    }),
    { name: "media-studio-auth" }
  )
);
