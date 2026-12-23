import { useCallback, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { CheckCircle2, FileDown, FlaskConical, Play, ShieldCheck, XCircle } from "lucide-react";
import { AppShell } from "../components/AppShell";
import { SettingTabs } from "../components/SettingTabs";
import { extractApiError } from "../services/apiClient";
import { selftestApi } from "../services/endpoints";
import { useInvoiceTemplateStore } from "../stores/invoiceTemplateStore";
import type { SelfTestRunResponse } from "../types/api";
import { exportTablePdf } from "../utils/exportPdf";
import { formatDateTime } from "../utils/format";

export function SelfTestPage() {
  const [searchParams] = useSearchParams();
  const tpl = useInvoiceTemplateStore();
  const [running, setRunning] = useState(false);
  const [result, setResult] = useState<SelfTestRunResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  const handleRun = useCallback(async () => {
    setRunning(true);
    setError(null);
    try {
      const res = await selftestApi.run();
      setResult(res);
    } catch (err) {
      setError(extractApiError(err, "Gagal menjalankan uji sistem internal."));
    } finally {
      setRunning(false);
    }
  }, []);

  useEffect(() => {
    if (searchParams.get("autorun") === "1") {
      void handleRun();
    }
  }, [searchParams, handleRun]);

  const handleExportPdf = () => {
    if (!result) return;
    exportTablePdf({
      filename: "laporan-uji-sistem-synchtech.pdf",
      title: "Laporan Hasil Uji Sistem Internal (Self-Test)",
      subtitle: `Dieksekusi: ${formatDateTime(result.executed_at)} • ${result.passed}/${result.total_tests} LULUS (${result.total_duration_ms} ms) • DB Terisolasi`,
      headers: ["Kode", "Modul", "Pengujian", "Ekspektasi", "Aktual", "Status"],
      rows: result.cases.map((c) => [
        c.code,
        c.module,
        c.title,
        c.expected,
        c.actual,
        c.passed ? "LULUS" : "GAGAL",
      ]),
      companyName: tpl.companyName,
      companyAddress: tpl.companyAddress,
    });
  };

  return (
    <AppShell
      title="Uji Sistem Internal (Self-Test)"
      subtitle="Software testing otomatis untuk memverifikasi seluruh fungsi & rumus perhitungan akuntansi"
    >
      <SettingTabs />

      <div className="space-y-5">
        <div className="rounded-xl bg-sky-50 border border-sky-200 p-4 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-start gap-3">
            <ShieldCheck className="h-5 w-5 text-sky-700 shrink-0 mt-0.5" />
            <div className="text-xs text-sky-900 space-y-0.5">
              <p className="font-bold">Isolasi Database 100% Aman</p>
              <p>
                Seluruh 11 skenario uji berjalan pada database sementara di memori (SQLite in-memory) menggunakan service &amp; rumus asli.
                Data toko Anda di database utama <strong>sama sekali tidak berubah</strong>.
              </p>
            </div>
          </div>
          <div className="flex flex-wrap gap-2">
            {result && (
              <button
                type="button"
                onClick={handleExportPdf}
                className="rounded-lg border border-emerald-300 bg-emerald-50 hover:bg-emerald-100 text-emerald-800 px-3.5 py-2 text-xs font-semibold inline-flex items-center gap-1.5"
              >
                <FileDown className="h-4 w-4" /> Export Laporan Uji (PDF)
              </button>
            )}
            <button
              type="button"
              id="btn-run-selftest"
              disabled={running}
              onClick={() => void handleRun()}
              className="rounded-lg bg-brand-600 hover:bg-brand-700 disabled:opacity-60 text-white px-4 py-2 text-xs font-semibold inline-flex items-center gap-1.5 shadow-sm"
            >
              {running ? (
                <FlaskConical className="h-4 w-4 animate-pulse" />
              ) : (
                <Play className="h-4 w-4" />
              )}
              {running ? "Sedang Menguji 11 Skenario..." : "Jalankan Uji Semua Fungsi & Perhitungan"}
            </button>
          </div>
        </div>

        {error && (
          <div className="rounded-lg bg-rose-50 border border-rose-200 px-4 py-2.5 text-sm text-rose-700">
            {error}
          </div>
        )}

        {!result && !running && (
          <div className="bg-white rounded-xl border border-dashed border-slate-300 p-10 text-center space-y-2">
            <FlaskConical className="h-10 w-10 text-slate-400 mx-auto" />
            <p className="text-sm font-semibold text-slate-800">Siap Menjalankan Pengujian Menyeluruh</p>
            <p className="text-xs text-slate-500 max-w-lg mx-auto">
              Klik tombol <strong>Jalankan Uji Semua Fungsi &amp; Perhitungan</strong> di atas untuk memverifikasi
              pembelian multi-item + ongkir HPP, penjualan multi-item + Auto-Potong DP, siklus servis &amp; SOP Gatekeeper,
              batal/refund DP, RMA, payroll, double-entry ledger, neraca, RBAC, dan sanitasi PII AI.
            </p>
          </div>
        )}

        {result && (
          <>
            <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
              <div className="bg-white rounded-xl border border-slate-200 p-4">
                <p className="text-xs text-slate-500">Total Skenario Uji</p>
                <p className="text-2xl font-bold text-slate-900 mt-1">{result.total_tests}</p>
              </div>
              <div className="bg-emerald-50 rounded-xl border border-emerald-200 p-4">
                <p className="text-xs text-emerald-700">Lulus</p>
                <p className="text-2xl font-bold text-emerald-900 mt-1">{result.passed}</p>
              </div>
              <div className={`rounded-xl border p-4 ${result.failed > 0 ? "bg-rose-50 border-rose-200" : "bg-white border-slate-200"}`}>
                <p className={`text-xs ${result.failed > 0 ? "text-rose-700" : "text-slate-500"}`}>Gagal</p>
                <p className={`text-2xl font-bold mt-1 ${result.failed > 0 ? "text-rose-900" : "text-slate-900"}`}>
                  {result.failed}
                </p>
              </div>
              <div className="bg-brand-900 text-white rounded-xl p-4">
                <p className="text-xs text-blue-200">Total Durasi</p>
                <p className="text-2xl font-bold mt-1">{result.total_duration_ms} ms</p>
              </div>
            </div>

            <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
              <div className="px-4 py-3 border-b border-slate-200 flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-sm font-bold text-slate-900">
                  Hasil Verifikasi Detail ({result.passed}/{result.total_tests} LULUS)
                </h2>
                <span className="text-[11px] text-slate-500">
                  Waktu eksekusi: {formatDateTime(result.executed_at)}
                </span>
              </div>
              <div className="divide-y divide-slate-100">
                {result.cases.map((c) => (
                  <div key={c.code} className="p-4 hover:bg-slate-50/70 transition space-y-1.5">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-mono text-[11px] font-bold bg-slate-100 text-slate-800 px-2 py-0.5 rounded">
                          {c.code}
                        </span>
                        <span className="text-[11px] font-semibold text-brand-700">{c.module}</span>
                        <h3 className="text-xs font-bold text-slate-900">{c.title}</h3>
                      </div>
                      <div className="flex items-center gap-2">
                        <span className="text-[10px] font-mono text-slate-400">{c.duration_ms} ms</span>
                        <span
                          className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[10px] font-bold ${
                            c.passed
                              ? "bg-emerald-100 text-emerald-800"
                              : "bg-rose-100 text-rose-800"
                          }`}
                        >
                          {c.passed ? <CheckCircle2 className="h-3 w-3" /> : <XCircle className="h-3 w-3" />}
                          {c.passed ? "LULUS" : "GAGAL"}
                        </span>
                      </div>
                    </div>
                    <div className="rounded-lg bg-slate-50 border border-slate-100 px-3 py-2 text-[11px] font-mono text-slate-700">
                      Rumus: {c.formula}
                    </div>
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-2 text-[11px]">
                      <div>
                        <span className="text-slate-500">Ekspektasi: </span>
                        <span className="text-slate-800 font-medium">{c.expected}</span>
                      </div>
                      <div>
                        <span className="text-slate-500">Aktual: </span>
                        <span className={c.passed ? "text-emerald-800 font-semibold" : "text-rose-700 font-semibold"}>
                          {c.actual}
                        </span>
                      </div>
                    </div>
                    <p className="text-[11px] text-slate-500">{c.details}</p>
                  </div>
                ))}
              </div>
            </div>
          </>
        )}
      </div>
    </AppShell>
  );
}
