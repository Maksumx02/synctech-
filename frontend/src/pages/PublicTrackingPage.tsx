import { useCallback, useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { CheckCircle2, Clock, RefreshCw, ShieldCheck, XCircle } from "lucide-react";
import { extractApiError } from "../services/apiClient";
import { publicApi } from "../services/endpoints";
import type { PublicTrackingResponse } from "../types/api";
import { formatDateTime, formatIDR, PUBLIC_PROGRESS_STEPS } from "../utils/format";

export function PublicTrackingPage() {
  const { token } = useParams<{ token: string }>();
  const [data, setData] = useState<PublicTrackingResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    setError(null);
    try {
      const res = await publicApi.track(token);
      setData(res);
    } catch (err) {
      setError(extractApiError(err, "Data pelacakan servis tidak ditemukan."));
    } finally {
      setLoading(false);
    }
  }, [token]);

  useEffect(() => {
    void load();
  }, [load]);

  const currentStepIndex = data
    ? PUBLIC_PROGRESS_STEPS.findIndex((step) => step.codes.includes(data.status_code))
    : -1;

  return (
    <div className="min-h-screen bg-slate-100 py-8 px-4">
      <div className="max-w-lg mx-auto space-y-4">
        <div className="bg-brand-900 text-white rounded-2xl p-6 shadow-lg flex items-center justify-between">
          <div>
            <p className="text-xs uppercase tracking-widest text-blue-200">Portal Pelacakan Servis</p>
            <h1 className="text-xl font-bold mt-1">SynchTech Solution</h1>
          </div>
          <button
            type="button"
            onClick={() => void load()}
            className="rounded-lg bg-white/10 hover:bg-white/20 p-2.5 transition"
            aria-label="Muat ulang status"
          >
            <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
          </button>
        </div>

        {loading && !data ? (
          <div className="bg-white rounded-2xl p-8 text-center text-sm text-slate-500 shadow">
            Memuat status pengerjaan unit...
          </div>
        ) : error ? (
          <div className="bg-white rounded-2xl p-8 text-center shadow space-y-2">
            <XCircle className="h-10 w-10 text-rose-500 mx-auto" />
            <p className="font-semibold text-slate-900">Tiket Tidak Ditemukan</p>
            <p className="text-xs text-slate-500">{error}</p>
          </div>
        ) : data ? (
          <div className="bg-white rounded-2xl p-6 shadow space-y-5">
            <div className="flex items-start justify-between gap-3 border-b border-slate-100 pb-4">
              <div>
                <p className="text-xs text-slate-500">Nomor Tiket</p>
                <p className="font-mono font-bold text-slate-900">{data.ticket_number}</p>
                <p className="text-sm text-slate-700 mt-1">
                  {data.device_brand} {data.device_model}
                </p>
                <p className="text-xs text-slate-500 mt-0.5">Telp: {data.masked_phone}</p>
              </div>
              <div className="text-right space-y-1">
                <span
                  className={`inline-block rounded-full px-3 py-1 text-xs font-semibold ${
                    data.status_code === "BATAL"
                      ? "bg-rose-100 text-rose-700"
                      : "bg-brand-100 text-brand-700"
                  }`}
                >
                  {data.status_label}
                </span>
                {data.is_under_warranty && (
                  <div className="flex items-center justify-end gap-1 text-[11px] font-medium text-emerald-700">
                    <ShieldCheck className="h-3.5 w-3.5" />
                    Klaim Garansi (RMA)
                  </div>
                )}
              </div>
            </div>

            {data.status_code === "BATAL" ? (
              <div className="rounded-xl bg-rose-50 border border-rose-200 p-4 text-center text-rose-800">
                <XCircle className="h-7 w-7 mx-auto mb-1 text-rose-600" />
                <p className="font-semibold text-sm">Servis Dibatalkan</p>
                <p className="text-xs mt-0.5">Silakan hubungi kasir untuk pengambilan unit / penyelesaian DP.</p>
              </div>
            ) : (
              <ol className="space-y-3">
                {PUBLIC_PROGRESS_STEPS.map((step, idx) => {
                  const done = idx < currentStepIndex;
                  const active = idx === currentStepIndex;
                  return (
                    <li key={step.label} className="flex items-center gap-3">
                      <span
                        className={`h-7 w-7 rounded-full flex items-center justify-center text-xs font-bold shrink-0 ${
                          done
                            ? "bg-emerald-500 text-white"
                            : active
                            ? "bg-brand-600 text-white ring-4 ring-brand-100"
                            : "bg-slate-100 text-slate-400"
                        }`}
                      >
                        {done ? <CheckCircle2 className="h-4 w-4" /> : idx + 1}
                      </span>
                      <span
                        className={`text-sm ${
                          active
                            ? "font-bold text-brand-900"
                            : done
                            ? "font-medium text-slate-800"
                            : "text-slate-400"
                        }`}
                      >
                        {step.label}
                      </span>
                    </li>
                  );
                })}
              </ol>
            )}

            <div className="rounded-xl bg-slate-50 border border-slate-100 p-4 space-y-2.5 text-xs">
              <div>
                <p className="text-slate-500">Keluhan Awal</p>
                <p className="text-slate-800 font-medium">{data.initial_complaint}</p>
              </div>
              {data.accessories_included && (
                <div className="pt-2 border-t border-slate-200">
                  <p className="text-slate-500">Kelengkapan Dititipkan</p>
                  <p className="text-slate-800 font-medium">{data.accessories_included}</p>
                </div>
              )}
              {data.estimated_duration && (
                <div className="pt-2 border-t border-slate-200 flex justify-between items-center">
                  <span className="text-slate-500">Estimasi Waktu Pengerjaan</span>
                  <span className="font-semibold text-slate-800">{data.estimated_duration}</span>
                </div>
              )}
              {data.approved_parts && data.approved_parts.length > 0 && (
                <div className="pt-2 border-t border-slate-200 space-y-1">
                  <p className="text-slate-500 font-medium">Sparepart Terpasang / Disetujui</p>
                  {data.approved_parts.map((part, idx) => (
                    <div key={`${part.name}-${idx}`} className="flex justify-between items-center text-slate-700">
                      <span>
                        {part.name} × {part.quantity}
                      </span>
                      <span className="font-semibold">
                        {formatIDR(Number(part.sell_price) * part.quantity)}
                      </span>
                    </div>
                  ))}
                </div>
              )}
              {(data.estimated_total || Number(data.dp_paid_total || 0) > 0 || (data.approved_parts && data.approved_parts.length > 0)) && (() => {
                const partsSum = (data.approved_parts ?? []).reduce(
                  (sum, p) => sum + Number(p.sell_price) * p.quantity,
                  0
                );
                const estTotalNum = Number(data.estimated_total ?? 0);
                const dpNum = Number(data.dp_paid_total ?? 0);
                const effectiveEstimate = estTotalNum > 0
                  ? Math.max(estTotalNum, Number(data.estimated_service_fee ?? 0) + partsSum)
                  : Number(data.estimated_service_fee ?? 0) + partsSum;
                const remaining = Math.max(0, effectiveEstimate - dpNum);
                return (
                  <div className="pt-2 border-t border-slate-200 space-y-1">
                    {effectiveEstimate > 0 && (
                      <div className="flex justify-between items-center">
                        <span className="text-slate-500">Estimasi Total Biaya</span>
                        <span className="font-bold text-slate-900">{formatIDR(effectiveEstimate)}</span>
                      </div>
                    )}
                    {dpNum > 0 && (
                      <div className="flex justify-between items-center text-emerald-700">
                        <span>Uang Muka (DP) Diterima</span>
                        <span className="font-semibold">- {formatIDR(dpNum)}</span>
                      </div>
                    )}
                    {dpNum > 0 && effectiveEstimate > 0 && (
                      <div className="flex justify-between items-center pt-1 border-t border-dashed border-slate-200">
                        <span className="text-slate-600 font-semibold">Sisa Estimasi Tagihan</span>
                        <span className="font-bold text-brand-900">{formatIDR(remaining)}</span>
                      </div>
                    )}
                  </div>
                );
              })()}
              <div className="pt-2 border-t border-slate-200 flex items-center gap-1.5 text-slate-500">
                <Clock className="h-3.5 w-3.5" />
                <span>Diperbarui: {formatDateTime(data.updated_at)}</span>
              </div>
            </div>

            {data.status_history && data.status_history.length > 0 && (
              <div className="rounded-xl bg-white border border-slate-200 p-4 space-y-2.5 text-xs">
                <p className="font-bold text-slate-800">Riwayat Progres Pengerjaan</p>
                <ol className="space-y-2 border-l-2 border-brand-200 pl-3">
                  {data.status_history.map((h, idx) => (
                    <li key={`${h.changed_at}-${idx}`} className="space-y-0.5">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-semibold text-slate-900">{h.status_label}</span>
                        <span className="text-[10px] text-slate-400 whitespace-nowrap">
                          {formatDateTime(h.changed_at)}
                        </span>
                      </div>
                      {h.notes && <p className="text-[11px] text-slate-600">{h.notes}</p>}
                    </li>
                  ))}
                </ol>
              </div>
            )}
          </div>
        ) : null}

        <p className="text-center text-[11px] text-slate-400">
          Halaman ini bersifat publik &amp; menyembunyikan data internal demi privasi pelanggan.
        </p>
      </div>
    </div>
  );
}
