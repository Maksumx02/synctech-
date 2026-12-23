import axios, { AxiosError } from "axios";

// WAJIB menggunakan baseURL relatif "/api" agar Auto-Failover Caddy (PC <-> Gateway)
// berjalan transparan tanpa hardcode IP server (Blueprint Sec 7.1).
export const apiClient = axios.create({
  baseURL: "/api",
  timeout: 15000,
  headers: {
    "Content-Type": "application/json",
  },
});

const STORAGE_KEY = "synchtech-auth";

function readStoredToken(): string | null {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as { state?: { token?: string | null } };
    return parsed?.state?.token ?? null;
  } catch {
    return null;
  }
}

apiClient.interceptors.request.use((config) => {
  const token = readStoredToken();
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

apiClient.interceptors.response.use(
  (response) => response,
  (error: AxiosError<{ detail?: string }>) => {
    if (error.response?.status === 401 && !window.location.pathname.startsWith("/track/")) {
      const reqUrl = error.config?.url ?? "";
      if (!reqUrl.includes("/auth/login") && !reqUrl.includes("/auth/qr-")) {
        localStorage.removeItem(STORAGE_KEY);
        if (window.location.pathname !== "/login") {
          window.location.href = "/login";
        }
      }
    }
    return Promise.reject(error);
  }
);

export function extractApiError(err: unknown, fallback = "Terjadi kesalahan pada server."): string {
  if (axios.isAxiosError(err)) {
    const detail = (err.response?.data as { detail?: unknown } | undefined)?.detail;
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail) && detail.length > 0) {
      const first = detail[0] as { msg?: string };
      if (first?.msg) return first.msg;
    }
    return err.message || fallback;
  }
  if (err instanceof Error) return err.message;
  return fallback;
}
