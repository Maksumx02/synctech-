import { create } from "zustand";
import { persist } from "zustand/middleware";
import type { User, UserRole } from "../types/api";
import { authApi } from "../services/endpoints";

interface AuthState {
  token: string | null;
  user: User | null;
  setAuth: (token: string, user: User) => void;
  logout: () => void;
  refreshMe: () => Promise<void>;
}

export function getRoleHomePath(role: UserRole): string {
  if (role === "TEKNISI") return "/teknisi";
  return "/dashboard";
}

export const useAuthStore = create<AuthState>()(
  persist(
    (set, get) => ({
      token: null,
      user: null,
      setAuth: (token, user) => set({ token, user }),
      logout: () => set({ token: null, user: null }),
      refreshMe: async () => {
        if (!get().token) return;
        try {
          const user = await authApi.me();
          set({ user });
        } catch {
          set({ token: null, user: null });
        }
      },
    }),
    {
      name: "synchtech-auth",
    }
  )
);
