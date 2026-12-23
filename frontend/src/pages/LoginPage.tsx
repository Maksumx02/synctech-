import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { KeyRound, QrCode, Shield } from "lucide-react";
import { extractApiError } from "../services/apiClient";
import { authApi } from "../services/endpoints";
import { getRoleHomePath, useAuthStore } from "../stores/authStore";
import type { QRLookupResponse } from "../types/api";
import { ROLE_LABELS } from "../utils/format";

export function LoginPage() {
  const navigate = useNavigate();
  const setAuth = useAuthStore((s) => s.setAuth);

  const [tab, setTab] = useState<"password" | "qr">("password");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");

  const [qrToken, setQrToken] = useState("");
  const [qrAccount, setQrAccount] = useState<QRLookupResponse | null>(null);
  const [pin, setPin] = useState("");

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handlePasswordLogin = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res = await authApi.login(username.trim(), password);
      setAuth(res.access_token, res.user);
      navigate(getRoleHomePath(res.user.role), { replace: true });
    } catch (err) {
      setError(extractApiError(err, "Login gagal. Periksa username & password."));
    } finally {
      setLoading(false);
    }
  };

  const handleQrLookup = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res = await authApi.qrLookup(qrToken.trim());
      setQrAccount(res);
      setPin("");
    } catch (err) {
      setError(extractApiError(err, "Kartu QR tidak ditemukan."));
    } finally {
      setLoading(false);
    }
  };

  const handlePinSubmit = async (e?: FormEvent) => {
    if (e) e.preventDefault();
    if (pin.length < 4 || pin.length > 6) {
      setError("PIN wajib 4 sampai 6 digit angka.");
      return;
    }
    setError(null);
    setLoading(true);
    try {
      const res = await authApi.qrPinLogin(qrToken.trim(), pin);
      setAuth(res.access_token, res.user);
      navigate(getRoleHomePath(res.user.role), { replace: true });
    } catch (err) {
      setError(extractApiError(err, "PIN tidak valid."));
      setPin("");
    } finally {
      setLoading(false);
    }
  };

  const appendDigit = (digit: string) => {
    if (pin.length < 6) setPin((prev) => prev + digit);
  };

  return (
    <div className="min-h-screen bg-gradient-to-br from-brand-900 via-brand-700 to-slate-900 flex items-center justify-center p-4">
      <div className="bg-white rounded-2xl shadow-2xl w-full max-w-md overflow-hidden">
        <div className="px-6 py-6 bg-slate-50 border-b border-slate-200 text-center">
          <div className="mx-auto mb-2 h-11 w-11 rounded-xl bg-brand-600 text-white flex items-center justify-center">
            <Shield className="h-6 w-6" />
          </div>
          <h1 className="text-xl font-bold text-slate-900">SynchTech Solution</h1>
          <p className="text-xs text-slate-500">Sistem Akuntansi & Manajemen Servis Laptop</p>
        </div>

        <div className="grid grid-cols-2 border-b border-slate-200 text-sm font-medium">
          <button
            type="button"
            onClick={() => {
              setTab("password");
              setError(null);
            }}
            className={`py-3 flex items-center justify-center gap-2 transition ${
              tab === "password"
                ? "text-brand-600 border-b-2 border-brand-600 bg-brand-50/50"
                : "text-slate-500 hover:text-slate-700"
            }`}
          >
            <KeyRound className="h-4 w-4" />
            Akun & Password
          </button>
          <button
            type="button"
            onClick={() => {
              setTab("qr");
              setError(null);
            }}
            className={`py-3 flex items-center justify-center gap-2 transition ${
              tab === "qr"
                ? "text-brand-600 border-b-2 border-brand-600 bg-brand-50/50"
                : "text-slate-500 hover:text-slate-700"
            }`}
          >
            <QrCode className="h-4 w-4" />
            Kartu QR + PIN
          </button>
        </div>

        <div className="p-6">
          {error && (
            <div className="mb-4 rounded-lg bg-rose-50 border border-rose-200 px-3 py-2 text-xs text-rose-700">
              {error}
            </div>
          )}

          {tab === "password" ? (
            <form onSubmit={handlePasswordLogin} className="space-y-4">
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Username</label>
                <input
                  type="text"
                  required
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2.5 text-sm focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-500/20"
                  placeholder="mis. kasir / teknisi1 / owner"
                  autoComplete="username"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Password</label>
                <input
                  type="password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2.5 text-sm focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-500/20"
                  placeholder="••••••••"
                  autoComplete="current-password"
                />
              </div>
              <button
                type="submit"
                disabled={loading}
                className="w-full rounded-lg bg-brand-600 hover:bg-brand-700 disabled:opacity-60 text-white py-2.5 text-sm font-semibold transition"
              >
                {loading ? "Memverifikasi..." : "Masuk Sistem"}
              </button>
            </form>
          ) : !qrAccount ? (
            <form onSubmit={handleQrLookup} className="space-y-4">
              <p className="text-xs text-slate-600">
                Pindai QR Kartu Akun User (scanner 2D atau tempel token). Login selalu mewajibkan input PIN 4–6 digit.
              </p>
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Token Kartu QR</label>
                <input
                  type="text"
                  required
                  value={qrToken}
                  onChange={(e) => setQrToken(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2.5 text-sm font-mono focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-500/20"
                  placeholder="Arahkan scanner ke kartu QR..."
                  autoFocus
                />
              </div>
              <button
                type="submit"
                disabled={loading}
                className="w-full rounded-lg bg-brand-600 hover:bg-brand-700 disabled:opacity-60 text-white py-2.5 text-sm font-semibold transition"
              >
                {loading ? "Mencari Akun..." : "Lanjut Input PIN"}
              </button>
            </form>
          ) : (
            <form onSubmit={handlePinSubmit} className="space-y-4">
              <div className="rounded-lg bg-brand-50 border border-brand-100 p-3 text-center">
                <p className="text-sm font-bold text-brand-900">{qrAccount.full_name}</p>
                <p className="text-xs text-brand-700">
                  @{qrAccount.username} • {ROLE_LABELS[qrAccount.role]}
                </p>
              </div>
              <div className="text-center">
                <input
                  type="password"
                  readOnly
                  value={pin}
                  className="w-48 text-center tracking-[0.6em] text-xl font-bold rounded-lg border border-slate-300 py-2 bg-slate-50"
                  placeholder="••••••"
                />
              </div>
              <div className="grid grid-cols-3 gap-2">
                {["1", "2", "3", "4", "5", "6", "7", "8", "9"].map((d) => (
                  <button
                    key={d}
                    type="button"
                    onClick={() => appendDigit(d)}
                    className="rounded-lg border border-slate-200 bg-slate-50 hover:bg-slate-100 py-3 text-lg font-semibold"
                  >
                    {d}
                  </button>
                ))}
                <button
                  type="button"
                  onClick={() => setPin((p) => p.slice(0, -1))}
                  className="rounded-lg border border-slate-200 bg-amber-50 hover:bg-amber-100 py-3 text-xs font-semibold text-amber-800"
                >
                  Hapus
                </button>
                <button
                  type="button"
                  onClick={() => appendDigit("0")}
                  className="rounded-lg border border-slate-200 bg-slate-50 hover:bg-slate-100 py-3 text-lg font-semibold"
                >
                  0
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setQrAccount(null);
                    setPin("");
                  }}
                  className="rounded-lg border border-slate-200 bg-rose-50 hover:bg-rose-100 py-3 text-xs font-semibold text-rose-700"
                >
                  Ganti
                </button>
              </div>
              <button
                type="submit"
                disabled={loading || pin.length < 4}
                className="w-full rounded-lg bg-brand-600 hover:bg-brand-700 disabled:opacity-60 text-white py-2.5 text-sm font-semibold transition"
              >
                {loading ? "Memverifikasi PIN..." : "Konfirmasi PIN & Masuk"}
              </button>
            </form>
          )}
        </div>
      </div>
    </div>
  );
}
