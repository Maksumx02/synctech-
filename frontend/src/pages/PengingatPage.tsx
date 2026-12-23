import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { AlertTriangle, Bell, Clock, ExternalLink, MessageCircle, RefreshCw } from "lucide-react";
import { AppShell } from "../components/AppShell";
import { extractApiError } from "../services/apiClient";
import { ticketsApi } from "../services/endpoints";
import { useAuthStore } from "../stores/authStore";
import type { ReminderKind, ReminderSummary } from "../types/api";
import { ADMIN_ORDER_STATUS_META, formatDateTime } from "../utils/format";

const KIND_STYLE: Record<ReminderKind, { badge: string; border: string; icon: typeof Bell }> = {
  TERLAMBAT: {
    badge: "bg-rose-100 text-rose-800 border-rose-200",
    border: "border-l-4 border-l-rose-500",
    icon: AlertTriangle,
  },
  BELUM_DIAMBIL: {
    badge: "bg-amber-100 text-amber-900 border-amber-200",
    border: "border-l-4 border-l-amber-500",
    icon: Clock,
  },
  BELUM_DIGARAP: {
    badge: "bg-sky-100 text-sky-900 border-sky-200",
    border: "border-l-4 border-l-sky-500",
    icon: Bell,
  },
};

export function PengingatPage() {
  const navigate = useNavigate();
  const user = useAuthStore((s) => s.user);
  const isTech = user?.role === "TEKNISI";

  const [data, setData] = useState<ReminderSummary | null>(null);
  const [filterKind, setFilterKind] = useState<"ALL" | ReminderKind>("ALL");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await ticketsApi.getReminders();
      setData(res);
      window.dispatchEvent(new Event("synchtech:reminders-refresh"));
    } catch (err) {
      setError(extractApiError(err, "Gagal memuat daftar pengingat servis."));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const items = (data?.items ?? []).filter((it) => filterKind === "ALL" || it.kind === filterKind);

  return (
    <AppShell
      title="Pengingat Servis Proaktif"
      subtitle="Pantau unit belum digarap, melewati estimasi selesai, dan selesai belum diambil > 7 hari"
    >
      {error && (
        <div className="mb-4 rounded-lg bg-rose-50 border border-rose-200 px-4 py-2.5 text-sm text-rose-700">
          {error}
        </div>
      )}

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 mb-5">
        <button
          type="button"
          onClick={() => setFilterKind("ALL")}
          className={`text-left rounded-xl border p-4 transition ${
            filterKind === "ALL"
              ? "bg-brand-900 text-white border-brand-900"
              : "bg-white text-slate-900 border-slate-200 hover:bg-slate-50"
          }`}
        >
          <p className={`text-xs ${filterKind === "ALL" ? "text-blue-200" : "text-slate-500"}`}>
            Total Pengingat
          </p>
          <p className="text-2xl font-bold mt-1">{data?.total ?? 0}</p>
        </button>

        <button
          type="button"
          onClick={() => setFilterKind("BELUM_DIGARAP")}
          className={`text-left rounded-xl border p-4 transition ${
            filterKind === "BELUM_DIGARAP"
              ? "bg-sky-600 text-white border-sky-600"
              : "bg-sky-50 text-sky-950 border-sky-200 hover:bg-sky-100"
          }`}
        >
          <p className={`text-xs ${filterKind === "BELUM_DIGARAP" ? "text-sky-100" : "text-sky-700"}`}>
            Belum Digarap
          </p>
          <p className="text-2xl font-bold mt-1">{data?.belum_digarap_count ?? 0}</p>
        </button>

        <button
          type="button"
          onClick={() => setFilterKind("TERLAMBAT")}
          className={`text-left rounded-xl border p-4 transition ${
            filterKind === "TERLAMBAT"
              ? "bg-rose-600 text-white border-rose-600"
              : "bg-rose-50 text-rose-950 border-rose-200 hover:bg-rose-100"
          }`}
        >
          <p className={`text-xs ${filterKind === "TERLAMBAT" ? "text-rose-100" : "text-rose-700"}`}>
            Terlambat (Lewat SLA)
          </p>
          <p className="text-2xl font-bold mt-1">{data?.terlambat_count ?? 0}</p>
        </button>

        <button
          type="button"
          onClick={() => setFilterKind("BELUM_DIAMBIL")}
          className={`text-left rounded-xl border p-4 transition ${
            filterKind === "BELUM_DIAMBIL"
              ? "bg-amber-600 text-white border-amber-600"
              : "bg-amber-50 text-amber-950 border-amber-200 hover:bg-amber-100"
          }`}
        >
          <p className={`text-xs ${filterKind === "BELUM_DIAMBIL" ? "text-amber-100" : "text-amber-800"}`}>
            Belum Diambil (&gt;7 Hari)
          </p>
          <p className="text-2xl font-bold mt-1">{data?.belum_diambil_count ?? 0}</p>
        </button>
      </div>

      <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
        <div className="px-4 py-3 border-b border-slate-200 flex items-center justify-between gap-2">
          <h2 className="text-sm font-bold text-slate-900">
            Daftar Tindak Lanjut ({items.length})
          </h2>
          <button
            type="button"
            onClick={() => void load()}
            className="rounded-lg border border-slate-300 bg-white hover:bg-slate-50 px-3 py-1.5 text-xs font-medium inline-flex items-center gap-1.5"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            Perbarui
          </button>
        </div>

        {items.length === 0 ? (
          <div className="p-10 text-center text-sm text-slate-500">
            {loading ? "Memuat pengingat servis..." : "Tidak ada pengingat servis pada kategori ini."}
          </div>
        ) : (
          <div className="divide-y divide-slate-100">
            {items.map((item) => {
              const style = KIND_STYLE[item.kind];
              const Icon = style.icon;
              return (
                <div
                  key={`${item.kind}-${item.ticket_id}`}
                  className={`p-4 flex flex-wrap items-center justify-between gap-3 hover:bg-slate-50/70 transition ${style.border}`}
                >
                  <div className="space-y-1 min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <span
                        className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[10px] font-bold ${style.badge}`}
                      >
                        <Icon className="h-3 w-3" />
                        {item.kind_label}
                      </span>
                      <span className="font-mono text-xs font-bold text-slate-900">
                        {item.ticket_number}
                      </span>
                      {item.device_code && (
                        <span className="font-mono text-[10px] text-slate-500">
                          ({item.device_code})
                        </span>
                      )}
                      <span
                        className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                          ADMIN_ORDER_STATUS_META[item.status].badgeClass
                        }`}
                      >
                        {ADMIN_ORDER_STATUS_META[item.status].label}
                      </span>
                    </div>
                    <p className="text-xs font-semibold text-slate-800">
                      {item.customer_name} — {item.device_label}
                    </p>
                    <p className="text-xs text-slate-600">
                      {item.message}
                      {item.estimated_due_at && (
                        <span className="text-slate-400">
                          {" "}• Tenggat: {formatDateTime(item.estimated_due_at)}
                        </span>
                      )}
                    </p>
                  </div>

                  <div className="flex flex-wrap items-center gap-1.5 shrink-0">
                    <button
                      type="button"
                      onClick={() =>
                        navigate(
                          isTech
                            ? "/teknisi"
                            : `/servis/tanda-terima?ticket=${encodeURIComponent(item.ticket_id)}`
                        )
                      }
                      className="rounded-lg bg-brand-600 hover:bg-brand-700 text-white px-3 py-1.5 text-xs font-semibold inline-flex items-center gap-1"
                    >
                      <ExternalLink className="h-3.5 w-3.5" />
                      Lihat Detail
                    </button>
                    {!isTech && (
                      <button
                        type="button"
                        onClick={async () => {
                          try {
                            const res = await ticketsApi.getWhatsappLink(item.ticket_id);
                            window.open(res.whatsapp_url, "_blank", "noopener,noreferrer");
                          } catch (err) {
                            setError(extractApiError(err));
                          }
                        }}
                        className="rounded-lg border border-emerald-300 bg-emerald-50 hover:bg-emerald-100 text-emerald-800 px-3 py-1.5 text-xs font-semibold inline-flex items-center gap-1"
                      >
                        <MessageCircle className="h-3.5 w-3.5" />
                        WA
                      </button>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </AppShell>
  );
}
