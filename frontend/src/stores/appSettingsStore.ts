import { create } from "zustand";
import { persist } from "zustand/middleware";

export type ThemeAccent = "blue" | "emerald" | "indigo" | "slate";
export type UiDensity = "comfortable" | "compact";
export type UiFontScale = "normal" | "large";

export interface AppSettingsConfig {
  themeAccent: ThemeAccent;
  density: UiDensity;
  fontScale: UiFontScale;
  showMiniQrInForms: boolean;
  sidebarCompact: boolean;
}

interface AppSettingsState extends AppSettingsConfig {
  updateSettings: (patch: Partial<AppSettingsConfig>) => void;
  resetSettings: () => void;
}

export const DEFAULT_APP_SETTINGS: AppSettingsConfig = {
  themeAccent: "blue",
  density: "comfortable",
  fontScale: "normal",
  showMiniQrInForms: true,
  sidebarCompact: false,
};

export const useAppSettingsStore = create<AppSettingsState>()(
  persist(
    (set) => ({
      ...DEFAULT_APP_SETTINGS,
      updateSettings: (patch) => set((state) => ({ ...state, ...patch })),
      resetSettings: () => set({ ...DEFAULT_APP_SETTINGS }),
    }),
    { name: "synchtech-app-settings" }
  )
);
