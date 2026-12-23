import { useCallback, useEffect, useState } from "react";
import { CheckCircle2, Download, FileDown, Printer, XCircle } from "lucide-react";
import { AppShell } from "../components/AppShell";
import { extractApiError } from "../services/apiClient";
import { accountingApi } from "../services/endpoints";
import { useAuthStore } from "../stores/authStore";
import { useInvoiceTemplateStore } from "../stores/invoiceTemplateStore";
import type {
  AuditLog,
  BalanceSheetReport,
  CashFlowReport,
  ChartOfAccount,
  GrossMarginReport,
  IncomeStatementReport,
  JournalEntry,
} from "../types/api";
import { downloadCsv } from "../utils/exportCsv";
import { exportTablePdf } from "../utils/exportPdf";
import { formatDateTime, formatIDR } from "../utils/format";

export type LaporanView = "laba-rugi" | "neraca" | "arus-kas" | "margin-kotor" | "jurnal-audit";

export function LaporanPage({ view }: { view: LaporanView }) {
  const user = useAuthStore((s) => s.user);
  const tpl = useInvoiceTemplateStore();
  const isOwner = user?.role === "OWNER";
  const isManagerUp = user?.role === "MANAGER" || user?.role === "OWNER";

  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [error, setError] = useState<string | null>(null);

  const [income, setIncome] = useState<IncomeStatementReport | null>(null);
  const [balanceSheet, setBalanceSheet] = useState<BalanceSheetReport | null>(null);
  const [cashFlow, setCashFlow] = useState<CashFlowReport | null>(null);
  const [margin, setMargin] = useState<GrossMarginReport | null>(null);
  const [journals, setJournals] = useState<JournalEntry[]>([]);
  const [coa, setCoa] = useState<ChartOfAccount[]>([]);
  const [auditLogs, setAuditLogs] = useState<AuditLog[]>([]);

  const loadAll = useCallback(async () => {
    setError(null);
    const params = { start_date: startDate || undefined, end_date: endDate || undefined };
    try {
      const [logs, accounts] = await Promise.all([
        accountingApi.listAuditLogs(),
        accountingApi.listCoa(),
      ]);
      setAuditLogs(logs);
      setCoa(accounts);
      if (isManagerUp) {
        const [m, j] = await Promise.all([
          accountingApi.getGrossMargin(params),
          accountingApi.listJournals(),
        ]);
        setMargin(m);
        setJournals(j);
      }
      if (isOwner) {
        const [inc, bs, cf] = await Promise.all([
          accountingApi.getIncomeStatement(params),
          accountingApi.getBalanceSheet({ as_of_date: endDate || undefined }),
          accountingApi.getCashFlow(params),
        ]);
        setIncome(inc);
        setBalanceSheet(bs);
        setCashFlow(cf);
      }
    } catch (err) {
      setError(extractApiError(err));
    }
  }, [startDate, endDate, isManagerUp, isOwner]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const acctMap = Object.fromEntries(coa.map((a) => [a.id, `${a.code} ${a.name}`]));

  const handleExport = () => {
    if (view === "laba-rugi" && income) {
      downloadCsv(
        "laporan-laba-rugi.csv",
        ["Kode", "Akun", "Tipe", "Saldo"],
        income.breakdown.map((r) => [r.account_code, r.account_name, r.account_type, r.balance])
      );
    } else if (view === "neraca" && balanceSheet) {
      downloadCsv(
        "laporan-neraca.csv",
        ["Kode", "Akun", "Tipe", "Saldo"],
        balanceSheet.rows.map((r) => [r.account_code, r.account_name, r.account_type, r.balance])
      );
    } else if (view === "arus-kas" && cashFlow) {
      downloadCsv(
        "laporan-arus-kas.csv",
        ["Kode", "Akun", "Kas Masuk", "Kas Keluar", "Bersih"],
        cashFlow.accounts.map((r) => [r.account_code, r.account_name, r.total_debit, r.total_credit, r.balance])
      );
    } else {
      downloadCsv(
        "audit-log.csv",
        ["Waktu", "Role", "Aksi", "Alasan", "Node"],
        auditLogs.map((l) => [formatDateTime(l.created_at), l.actor_role, l.action, l.reason ?? "", l.node_origin])
      );
    }
  };

  const handleExportPdf = () => {
    const periodSub = startDate || endDate ? `Periode: ${startDate || "Awal"} s/d ${endDate || "Sekarang"}` : undefined;
    if (view === "laba-rugi" && income) {
      exportTablePdf({
        filename: "laporan-laba-rugi.pdf",
        title: "Laporan Laba Rugi",
        subtitle: `${periodSub ? `${periodSub} • ` : ""}Laba Bersih: ${formatIDR(income.net_profit)}`,
        headers: ["Kode", "Akun", "Tipe", "Saldo"],
        rows: income.breakdown.map((r) => [r.account_code, r.account_name, r.account_type, formatIDR(r.balance)]),
        companyName: tpl.companyName,
        companyAddress: tpl.companyAddress,
      });
    } else if (view === "neraca" && balanceSheet) {
      exportTablePdf({
        filename: "laporan-neraca.pdf",
        title: "Laporan Neraca",
        subtitle: `Per tanggal ${balanceSheet.as_of_date} • ${balanceSheet.is_balanced ? "Seimbang" : "Tidak Seimbang"}`,
        headers: ["Kode", "Akun", "Tipe", "Saldo"],
        rows: balanceSheet.rows.map((r) => [r.account_code, r.account_name, r.account_type, formatIDR(r.balance)]),
        companyName: tpl.companyName,
        companyAddress: tpl.companyAddress,
      });
    } else if (view === "arus-kas" && cashFlow) {
      exportTablePdf({
        filename: "laporan-arus-kas.pdf",
        title: "Laporan Arus Kas",
        subtitle: periodSub,
        headers: ["Kode", "Akun", "Kas Masuk", "Kas Keluar", "Bersih"],
        rows: cashFlow.accounts.map((r) => [
          r.account_code,
          r.account_name,
          formatIDR(r.total_debit),
          formatIDR(r.total_credit),
          formatIDR(r.balance),
        ]),
        companyName: tpl.companyName,
        companyAddress: tpl.companyAddress,
      });
    } else if (view === "margin-kotor" && margin) {
      exportTablePdf({
        filename: "laporan-margin-kotor.pdf",
        title: "Laporan Margin Kotor",
        subtitle: periodSub,
        headers: ["Komponen", "Nilai"],
        rows: [
          ["Pendapatan Jasa", formatIDR(margin.service_revenue)],
          ["Pendapatan Sparepart", formatIDR(margin.sparepart_revenue)],
          ["Pendapatan Jasa Cek", formatIDR(margin.check_fee_revenue)],
          ["Total Pendapatan", formatIDR(margin.total_revenue)],
          ["Total HPP", formatIDR(margin.total_cogs)],
          ["Laba Kotor", formatIDR(margin.gross_profit)],
        ],
        companyName: tpl.companyName,
        companyAddress: tpl.companyAddress,
      });
    } else {
      exportTablePdf({
        filename: "jurnal-audit-log.pdf",
        title: "Audit Log & Jurnal",
        subtitle: periodSub,
        headers: ["Waktu", "Role", "Aksi", "Alasan", "Node"],
        rows: auditLogs.map((l) => [formatDateTime(l.created_at), l.actor_role, l.action, l.reason ?? "", l.node_origin]),
        companyName: tpl.companyName,
        companyAddress: tpl.companyAddress,
      });
    }
  };

  const titleMap: Record<LaporanView, string> = {
    "laba-rugi": "Laporan Laba Rugi",
    neraca: "Laporan Neraca",
    "arus-kas": "Laporan Arus Kas",
    "margin-kotor": "Laporan Margin Kotor",
    "jurnal-audit": "Buku Jurnal & Audit Log",
  };

  return (
    <AppShell title={titleMap[view]} subtitle="Laporan keuangan real-time sesuai standar akuntansi Accurate">
      {error && (
        <div className="mb-4 rounded-lg bg-rose-50 border border-rose-200 px-4 py-2.5 text-sm text-rose-700">
          {error}
        </div>
      )}

      <div className="no-print bg-white rounded-xl border border-slate-200 px-3 py-2.5 flex flex-wrap items-center justify-between gap-2 mb-5">
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <input type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)} className="rounded-lg border border-slate-300 px-2.5 py-1.5" />
          <span className="text-slate-400">s/d</span>
          <input type="date" value={endDate} onChange={(e) => setEndDate(e.target.value)} className="rounded-lg border border-slate-300 px-2.5 py-1.5" />
        </div>
        <div className="flex gap-1.5">
          <button type="button" onClick={handleExport} className="rounded-lg border border-slate-300 bg-white hover:bg-slate-50 px-3 py-1.5 text-xs font-medium flex items-center gap-1.5">
            <Download className="h-3.5 w-3.5" /> Simpan
          </button>
          <button type="button" onClick={handleExportPdf} className="rounded-lg border border-emerald-300 bg-emerald-50 hover:bg-emerald-100 text-emerald-800 px-3 py-1.5 text-xs font-semibold flex items-center gap-1.5">
            <FileDown className="h-3.5 w-3.5" /> PDF
          </button>
          <button type="button" onClick={() => window.print()} className="rounded-lg border border-slate-300 bg-white hover:bg-slate-50 px-3 py-1.5 text-xs font-medium flex items-center gap-1.5">
            <Printer className="h-3.5 w-3.5" /> Cetak
          </button>
        </div>
      </div>

      {view === "laba-rugi" && income && (
        <div className="print-target bg-white rounded-xl border border-slate-200 p-6 max-w-3xl space-y-2 text-sm">
          {income.breakdown.map((row) => (
            <div key={row.account_code} className="flex justify-between py-1 border-b border-slate-100 text-xs">
              <span><span className="font-mono text-slate-500 mr-2">{row.account_code}</span>{row.account_name}</span>
              <span className="font-medium">{formatIDR(row.balance)}</span>
            </div>
          ))}
          <div className="flex justify-between pt-3 font-semibold"><span>Total Pendapatan</span><span>{formatIDR(income.total_revenue)}</span></div>
          <div className="flex justify-between text-rose-700"><span>Total HPP</span><span>({formatIDR(income.total_cogs)})</span></div>
          <div className="flex justify-between border-t pt-2 font-bold"><span>Laba Kotor</span><span>{formatIDR(income.gross_profit)}</span></div>
          <div className="flex justify-between text-rose-700"><span>Total Beban Operasional</span><span>({formatIDR(income.total_operating_expense)})</span></div>
          <div className="flex justify-between border-t-2 border-slate-900 pt-3 text-base font-bold text-brand-900"><span>Laba Bersih</span><span>{formatIDR(income.net_profit)}</span></div>
        </div>
      )}

      {view === "neraca" && balanceSheet && (
        <div className="print-target bg-white rounded-xl border border-slate-200 p-6 space-y-4">
          <div className="flex items-center justify-between border-b pb-3">
            <p className="text-xs text-slate-500">Per tanggal {balanceSheet.as_of_date}</p>
            <span className={`inline-flex items-center gap-1 rounded-full px-3 py-1 text-xs font-bold ${balanceSheet.is_balanced ? "bg-emerald-100 text-emerald-700" : "bg-rose-100 text-rose-700"}`}>
              {balanceSheet.is_balanced ? <CheckCircle2 className="h-3.5 w-3.5" /> : <XCircle className="h-3.5 w-3.5" />}
              {balanceSheet.is_balanced ? "Seimbang" : "Tidak Seimbang"}
            </span>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-6 text-xs">
            <div className="space-y-1.5">
              <h3 className="font-bold uppercase">Aset</h3>
              {balanceSheet.rows.filter((r) => r.account_type === "ASSET").map((r) => (
                <div key={r.account_code} className="flex justify-between py-1 border-b border-slate-100">
                  <span>{r.account_code} {r.account_name}</span>
                  <span className="font-semibold">{formatIDR(r.balance)}</span>
                </div>
              ))}
              <div className="flex justify-between pt-2 font-bold text-sm border-t-2 border-slate-800"><span>Total Aset</span><span>{formatIDR(balanceSheet.total_assets)}</span></div>
            </div>
            <div className="space-y-1.5">
              <h3 className="font-bold uppercase">Kewajiban &amp; Ekuitas</h3>
              {balanceSheet.rows.filter((r) => r.account_type !== "ASSET").map((r) => (
                <div key={r.account_code} className="flex justify-between py-1 border-b border-slate-100">
                  <span>{r.account_code} {r.account_name}</span>
                  <span className="font-semibold">{formatIDR(r.balance)}</span>
                </div>
              ))}
              <div className="flex justify-between py-1 border-b border-slate-100 text-brand-700 font-semibold">
                <span>Laba Periode Berjalan</span>
                <span>{formatIDR(balanceSheet.current_period_net_profit)}</span>
              </div>
              <div className="flex justify-between pt-2 font-bold text-sm border-t-2 border-slate-800">
                <span>Total Kewajiban + Ekuitas</span>
                <span>{formatIDR(Number(balanceSheet.total_liabilities) + Number(balanceSheet.total_equity) + Number(balanceSheet.current_period_net_profit))}</span>
              </div>
            </div>
          </div>
        </div>
      )}

      {view === "arus-kas" && cashFlow && (
        <div className="print-target bg-white rounded-xl border border-slate-200 p-6 space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <div className="rounded-xl bg-emerald-50 border border-emerald-200 p-4"><p className="text-xs text-emerald-700">Kas Masuk</p><p className="text-lg font-bold text-emerald-900">{formatIDR(cashFlow.cash_in)}</p></div>
            <div className="rounded-xl bg-rose-50 border border-rose-200 p-4"><p className="text-xs text-rose-700">Kas Keluar</p><p className="text-lg font-bold text-rose-900">{formatIDR(cashFlow.cash_out)}</p></div>
            <div className="rounded-xl bg-brand-900 text-white p-4"><p className="text-xs text-blue-200">Arus Kas Bersih</p><p className="text-lg font-bold">{formatIDR(cashFlow.net_cash_flow)}</p></div>
          </div>
          <table className="w-full text-xs">
            <thead>
              <tr className="text-left text-slate-500 border-b"><th className="py-2">Akun Kas / Bank</th><th className="py-2 text-right">Masuk</th><th className="py-2 text-right">Keluar</th><th className="py-2 text-right">Selisih</th></tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {cashFlow.accounts.map((r) => (
                <tr key={r.account_code}>
                  <td className="py-2 font-medium">{r.account_code} {r.account_name}</td>
                  <td className="py-2 text-right text-emerald-700">{formatIDR(r.total_debit)}</td>
                  <td className="py-2 text-right text-rose-700">{formatIDR(r.total_credit)}</td>
                  <td className="py-2 text-right font-bold">{formatIDR(r.balance)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {view === "margin-kotor" && margin && (
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
          <div className="bg-white rounded-xl border border-slate-200 p-4"><p className="text-xs text-slate-500">Pendapatan Jasa</p><p className="text-lg font-bold mt-1">{formatIDR(margin.service_revenue)}</p></div>
          <div className="bg-white rounded-xl border border-slate-200 p-4"><p className="text-xs text-slate-500">Penjualan Barang</p><p className="text-lg font-bold mt-1">{formatIDR(margin.sparepart_revenue)}</p></div>
          <div className="bg-white rounded-xl border border-slate-200 p-4"><p className="text-xs text-slate-500">Total HPP</p><p className="text-lg font-bold text-rose-700 mt-1">{formatIDR(margin.total_cogs)}</p></div>
          <div className="bg-brand-900 text-white rounded-xl p-4"><p className="text-xs text-blue-200">Margin Kotor</p><p className="text-lg font-bold mt-1">{formatIDR(margin.gross_profit)}</p></div>
        </div>
      )}

      {view === "jurnal-audit" && (
        <div className="space-y-5">
          {isManagerUp && (
            <div className="bg-white rounded-xl border border-slate-200 p-4 divide-y divide-slate-100 text-xs max-h-[26rem] overflow-y-auto">
              <h2 className="font-semibold text-sm pb-2">Buku Jurnal Umum ({journals.length})</h2>
              {journals.map((j) => (
                <div key={j.id} className="py-2.5 space-y-1">
                  <div className="flex justify-between"><span className="font-mono font-bold">{j.journal_number}</span><span className="text-slate-500">{j.entry_date} • {j.reference_type}</span></div>
                  <p className="text-slate-700">{j.description}</p>
                  <div className="pl-3 border-l-2 border-brand-200 space-y-0.5 text-[11px]">
                    {j.lines.map((l) => (
                      <div key={l.id} className="flex justify-between gap-2">
                        <span>{acctMap[l.account_id] ?? l.account_id}</span>
                        <span className="font-mono whitespace-nowrap">D: {formatIDR(l.debit)} | K: {formatIDR(l.credit)}</span>
                      </div>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          )}

          <div className="bg-white rounded-xl border border-slate-200 p-4 overflow-x-auto">
            <h2 className="font-semibold text-sm mb-2">Audit Log ({auditLogs.length})</h2>
            <table className="w-full text-xs">
              <thead>
                <tr className="text-left text-slate-500 border-b"><th className="py-2 pr-2">Waktu</th><th className="py-2 pr-2">Role</th><th className="py-2 pr-2">Aksi</th><th className="py-2 pr-2">Alasan</th><th className="py-2">Node</th></tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {auditLogs.map((log) => (
                  <tr key={log.id}>
                    <td className="py-2 pr-2 whitespace-nowrap">{formatDateTime(log.created_at)}</td>
                    <td className="py-2 pr-2 font-semibold">{log.actor_role}</td>
                    <td className="py-2 pr-2 font-mono">{log.action}</td>
                    <td className="py-2 pr-2">{log.reason ?? "-"}</td>
                    <td className="py-2">{log.node_origin}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </AppShell>
  );
}
