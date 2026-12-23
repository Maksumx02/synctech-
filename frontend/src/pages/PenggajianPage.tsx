import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Wallet } from "lucide-react";
import { AppShell } from "../components/AppShell";
import { ListToolbar } from "../components/ListToolbar";
import { extractApiError } from "../services/apiClient";
import { accountingApi, usersApi } from "../services/endpoints";
import { useAuthStore } from "../stores/authStore";
import { useInvoiceTemplateStore } from "../stores/invoiceTemplateStore";
import type { ChartOfAccount, PayrollCategory, PayrollPayment, User } from "../types/api";
import { downloadCsv } from "../utils/exportCsv";
import { exportTablePdf } from "../utils/exportPdf";
import { formatIDR } from "../utils/format";

const CATEGORY_META: Record<PayrollCategory, { label: string; badge: string; desc: string }> = {
  GAJI: {
    label: "Gaji (Senior)",
    badge: "bg-blue-100 text-blue-800",
    desc: "6-201 Beban Gaji Karyawan — khusus karyawan senior/terpercaya",
  },
  HONOR: {
    label: "Honor (Magang/Junior)",
    badge: "bg-amber-100 text-amber-800",
    desc: "6-202 Beban Honor Magang & Junior — siswa magang & staf belum senior",
  },
  UANG_MAKAN: {
    label: "Uang Makan",
    badge: "bg-emerald-100 text-emerald-800",
    desc: "6-203 Beban Uang Makan & Transport",
  },
};

export function PenggajianPage() {
  const user = useAuthStore((s) => s.user);
  const tpl = useInvoiceTemplateStore();
  const isManagerUp = user?.role === "MANAGER" || user?.role === "OWNER";

  const [msg, setMsg] = useState<{ kind: "ok" | "err"; text: string } | null>(null);
  const [search, setSearch] = useState("");
  const [rows, setRows] = useState<PayrollPayment[]>([]);
  const [cashAccounts, setCashAccounts] = useState<ChartOfAccount[]>([]);
  const [staff, setStaff] = useState<User[]>([]);

  const [category, setCategory] = useState<PayrollCategory>(isManagerUp ? "GAJI" : "UANG_MAKAN");
  const [recipientName, setRecipientName] = useState("");
  const [amount, setAmount] = useState("");
  const [accountId, setAccountId] = useState("");
  const [periodLabel, setPeriodLabel] = useState("");
  const [notes, setNotes] = useState("");

  const loadAll = useCallback(async () => {
    try {
      const [hist, cb] = await Promise.all([
        accountingApi.listPayroll(),
        accountingApi.listCashBankAccounts(),
      ]);
      setRows(hist);
      setCashAccounts(cb);
      if (cb.length > 0) setAccountId((prev) => prev || cb[0].id);

      if (user?.role === "OWNER") {
        setStaff(await usersApi.list().catch(() => []));
      }
    } catch (err) {
      setMsg({ kind: "err", text: extractApiError(err) });
    }
  }, [user?.role]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const submitForm = async (resetAfter: boolean) => {
    setMsg(null);
    if (!recipientName.trim()) {
      setMsg({ kind: "err", text: "Nama penerima wajib diisi." });
      return;
    }
    if (Number(amount) <= 0) {
      setMsg({ kind: "err", text: "Nominal pembayaran harus lebih dari Rp 0." });
      return;
    }
    try {
      const saved = await accountingApi.createPayroll({
        category,
        recipient_name: recipientName.trim(),
        amount,
        account_id: accountId || null,
        period_label: periodLabel.trim() || undefined,
        notes: notes.trim() || undefined,
      });
      await loadAll();
      if (resetAfter) {
        setRecipientName("");
        setAmount("");
        setNotes("");
      }
      setMsg({
        kind: "ok",
        text: `Pembayaran ${CATEGORY_META[saved.category].label} untuk ${saved.recipient_name} (${formatIDR(saved.amount)}) tersimpan • ${saved.journal_number}.`,
      });
    } catch (err) {
      setMsg({ kind: "err", text: extractApiError(err) });
    }
  };

  const q = search.trim().toLowerCase();
  const filtered = rows.filter((r) => {
    if (!q) return true;
    return (
      r.journal_number.toLowerCase().includes(q) ||
      r.recipient_name.toLowerCase().includes(q) ||
      r.description.toLowerCase().includes(q)
    );
  });

  const totalShown = filtered.reduce((acc, r) => acc + Number(r.amount), 0);

  return (
    <AppShell
      title="Gaji, Honor & Uang Makan"
      subtitle={
        isManagerUp
          ? "Pencatatan terpisah: Gaji (karyawan senior), Honor (magang/junior), dan Uang Makan"
          : "Pencatatan Uang Makan harian (Gaji & Honor khusus Manager/Owner)"
      }
    >
      {msg && (
        <div className={`mb-4 rounded-lg px-4 py-2.5 text-sm border ${msg.kind === "ok" ? "bg-emerald-50 border-emerald-200 text-emerald-800" : "bg-rose-50 border-rose-200 text-rose-700"}`}>
          {msg.text}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <form
          onSubmit={(e: FormEvent) => {
            e.preventDefault();
            void submitForm(false);
          }}
          className="bg-white rounded-xl border border-slate-200 p-5 space-y-3 h-fit"
        >
          <div className="flex items-center gap-2 pb-2 border-b border-slate-100">
            <Wallet className="h-4 w-4 text-brand-600" />
            <h2 className="font-semibold text-sm text-slate-900">Input Pembayaran</h2>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">Kategori Pembayaran</label>
            <select
              value={category}
              onChange={(e) => setCategory(e.target.value as PayrollCategory)}
              disabled={!isManagerUp}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm disabled:bg-slate-100"
            >
              {isManagerUp && <option value="GAJI">Gaji Karyawan (Senior)</option>}
              {isManagerUp && <option value="HONOR">Honor (Magang / Junior)</option>}
              <option value="UANG_MAKAN">Uang Makan &amp; Transport</option>
            </select>
            <p className="text-[10px] text-slate-500 mt-1">{CATEGORY_META[category].desc}</p>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">Nama Penerima *</label>
            <input
              required
              list="payroll-staff-list"
              value={recipientName}
              onChange={(e) => setRecipientName(e.target.value)}
              placeholder="Pilih staf atau ketik nama magang..."
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            {staff.length > 0 && (
              <datalist id="payroll-staff-list">
                {staff.map((s) => (
                  <option key={s.id} value={s.full_name} />
                ))}
              </datalist>
            )}
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">Nominal (Rp) *</label>
            <input
              required
              type="number"
              min={1}
              value={amount}
              onChange={(e) => setAmount(e.target.value)}
              placeholder="0"
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">Sumber Dana (Kas / Bank / QRIS)</label>
            <select
              required
              value={accountId}
              onChange={(e) => setAccountId(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            >
              {cashAccounts.map((a) => (
                <option key={a.id} value={a.id}>{a.code} — {a.name}</option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">Periode (opsional)</label>
            <input
              value={periodLabel}
              onChange={(e) => setPeriodLabel(e.target.value)}
              placeholder="mis. Desember 2026 / Harian"
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">Catatan (opsional)</label>
            <input
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="Keterangan tambahan..."
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>

          <div className="flex justify-end gap-2 pt-2 border-t border-slate-100">
            <button
              type="submit"
              className="rounded-lg bg-brand-600 hover:bg-brand-700 text-white px-4 py-2 text-xs font-semibold"
            >
              Simpan
            </button>
            <button
              type="button"
              onClick={() => void submitForm(true)}
              className="rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white px-4 py-2 text-xs font-semibold"
            >
              Simpan &amp; Baru
            </button>
          </div>
        </form>

        <div className="lg:col-span-2 space-y-3">
          <ListToolbar
            onPrint={() => window.print()}
            onExport={() =>
              downloadCsv(
                "pembayaran-gaji-honor-makan.csv",
                ["No. Jurnal", "Tanggal", "Kategori", "Penerima", "Sumber Dana", "Nominal", "Keterangan"],
                filtered.map((r) => [
                  r.journal_number,
                  r.entry_date,
                  CATEGORY_META[r.category].label,
                  r.recipient_name,
                  `${r.account_code} ${r.account_name}`,
                  r.amount,
                  r.description,
                ])
              )
            }
            onRefresh={() => void loadAll()}
            onExportPdf={() =>
              exportTablePdf({
                filename: "pembayaran-gaji-honor-makan.pdf",
                title: "Riwayat Gaji, Honor & Uang Makan",
                headers: ["Tanggal", "Kategori", "Penerima", "Sumber Dana", "Nominal", "Jurnal"],
                rows: filtered.map((r) => [
                  r.entry_date,
                  CATEGORY_META[r.category].label,
                  r.recipient_name,
                  `${r.account_code} ${r.account_name}`,
                  formatIDR(r.amount),
                  r.journal_number,
                ]),
                companyName: tpl.companyName,
                companyAddress: tpl.companyAddress,
              })
            }
            searchValue={search}
            onSearchChange={setSearch}
            searchPlaceholder="Cari jurnal / penerima..."
          />

          <div className="print-target bg-white rounded-xl border border-slate-200 p-4 overflow-x-auto">
            <div className="flex items-center justify-between mb-3 text-xs">
              <span className="font-semibold text-slate-700">Riwayat Pembayaran ({filtered.length})</span>
              <span className="font-bold text-slate-900">Total: {formatIDR(totalShown)}</span>
            </div>
            <table className="w-full text-xs">
              <thead>
                <tr className="text-left text-slate-500 border-b">
                  <th className="py-2 pr-2">Tanggal</th>
                  <th className="py-2 pr-2">Kategori</th>
                  <th className="py-2 pr-2">Penerima</th>
                  <th className="py-2 pr-2">Akun Kas/Bank</th>
                  <th className="py-2 pr-2 text-right">Nominal</th>
                  <th className="py-2">No. Jurnal</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filtered.map((r) => (
                  <tr key={r.id}>
                    <td className="py-2.5 pr-2 whitespace-nowrap text-slate-500">{r.entry_date}</td>
                    <td className="py-2.5 pr-2">
                      <span className={`rounded-full px-2 py-0.5 text-[10px] font-semibold whitespace-nowrap ${CATEGORY_META[r.category].badge}`}>
                        {CATEGORY_META[r.category].label}
                      </span>
                    </td>
                    <td className="py-2.5 pr-2 font-medium text-slate-800">{r.recipient_name}</td>
                    <td className="py-2.5 pr-2 text-slate-600">{r.account_code} — {r.account_name}</td>
                    <td className="py-2.5 pr-2 text-right font-semibold">{formatIDR(r.amount)}</td>
                    <td className="py-2 font-mono text-[11px] text-slate-500">{r.journal_number}</td>
                  </tr>
                ))}
                {filtered.length === 0 && (
                  <tr>
                    <td colSpan={6} className="py-6 text-center text-slate-400">
                      Belum ada riwayat pembayaran.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </AppShell>
  );
}
