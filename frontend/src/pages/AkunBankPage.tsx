import { useCallback, useEffect, useState, type FormEvent } from "react";
import { ArrowRightLeft, Landmark, QrCode, Wallet } from "lucide-react";
import { AppShell } from "../components/AppShell";
import { extractApiError } from "../services/apiClient";
import { accountingApi } from "../services/endpoints";
import { useAuthStore } from "../stores/authStore";
import type { CashBankBalanceRow, ChartOfAccount } from "../types/api";
import { formatIDR } from "../utils/format";

export type AkunBankView = "kas-bank" | "transfer" | "coa";

export function AkunBankPage({ view }: { view: AkunBankView }) {
  const user = useAuthStore((s) => s.user);
  const isOwner = user?.role === "OWNER";
  const isManagerUp = user?.role === "MANAGER" || user?.role === "OWNER";

  const [msg, setMsg] = useState<{ kind: "ok" | "err"; text: string } | null>(null);
  const [cashAccounts, setCashAccounts] = useState<ChartOfAccount[]>([]);
  const [balances, setBalances] = useState<CashBankBalanceRow[]>([]);
  const [coa, setCoa] = useState<ChartOfAccount[]>([]);

  const [newCode, setNewCode] = useState("1-106");
  const [newName, setNewName] = useState("");
  const [newOpening, setNewOpening] = useState("0");

  const [fromId, setFromId] = useState("");
  const [toId, setToId] = useState("");
  const [trfAmount, setTrfAmount] = useState("");
  const [trfNotes, setTrfNotes] = useState("");

  const loadAll = useCallback(async () => {
    try {
      const [cb, allCoa] = await Promise.all([
        accountingApi.listCashBankAccounts(),
        accountingApi.listCoa(),
      ]);
      setCashAccounts(cb);
      setCoa(allCoa);
      if (cb.length >= 2) {
        setFromId((p) => p || cb[0].id);
        setToId((p) => p || cb[1].id);
      }
      if (isManagerUp) setBalances(await accountingApi.getCashBankBalances());
    } catch (err) {
      setMsg({ kind: "err", text: extractApiError(err) });
    }
  }, [isManagerUp]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const handleCreateBank = async (e: FormEvent) => {
    e.preventDefault();
    setMsg(null);
    try {
      await accountingApi.createCoa({
        code: newCode.trim(),
        name: newName.trim(),
        account_type: "ASSET",
        normal_balance: "DEBIT",
        is_cash_or_bank: true,
        opening_balance: newOpening || "0",
      });
      setMsg({ kind: "ok", text: `Akun '${newName}' berhasil ditambahkan.` });
      setNewName("");
      setNewOpening("0");
      await loadAll();
    } catch (err) {
      setMsg({ kind: "err", text: extractApiError(err) });
    }
  };

  const handleTransfer = async (e: FormEvent) => {
    e.preventDefault();
    setMsg(null);
    try {
      const entry = await accountingApi.transferCashBank({
        from_account_id: fromId,
        to_account_id: toId,
        amount: trfAmount,
        notes: trfNotes || undefined,
      });
      setTrfAmount("");
      setTrfNotes("");
      setMsg({ kind: "ok", text: `Transfer berhasil (${entry.journal_number}).` });
      await loadAll();
    } catch (err) {
      setMsg({ kind: "err", text: extractApiError(err) });
    }
  };

  const iconForAccount = (name: string) => {
    const low = name.toLowerCase();
    if (low.includes("qris")) return QrCode;
    if (low.includes("bank") || low.includes("rekening")) return Landmark;
    return Wallet;
  };

  const metaByView = {
    "kas-bank": { title: "Kas & Bank", sub: "Kas Tunai, Rekening Bank, QRIS Bank, QRIS DANA & E-Wallet" },
    transfer: { title: "Transfer Kas / Bank", sub: "Pemindahan saldo antar akun kas, bank & QRIS" },
    coa: { title: "Daftar Akun (CoA)", sub: "Struktur akun perkiraan & saldo awal" },
  }[view];

  return (
    <AppShell title={metaByView.title} subtitle={metaByView.sub}>
      {msg && (
        <div className={`mb-4 rounded-lg px-4 py-2.5 text-sm border ${msg.kind === "ok" ? "bg-emerald-50 border-emerald-200 text-emerald-800" : "bg-rose-50 border-rose-200 text-rose-700"}`}>
          {msg.text}
        </div>
      )}

      {view === "kas-bank" && (
        <div className="space-y-6">
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
            {(isManagerUp ? balances : cashAccounts.map((a) => ({ ...a, total_debit: "0", total_credit: "0", current_balance: a.opening_balance }))).map((acct) => {
              const Icon = iconForAccount(acct.name);
              return (
                <div key={acct.id} className="bg-white rounded-xl border border-slate-200 p-5 space-y-2">
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <p className="text-[11px] font-mono text-slate-500">{acct.code}</p>
                      <h3 className="font-bold text-slate-900">{acct.name}</h3>
                    </div>
                    <span className="h-9 w-9 rounded-lg bg-brand-50 text-brand-600 flex items-center justify-center shrink-0">
                      <Icon className="h-4 w-4" />
                    </span>
                  </div>
                  {isManagerUp ? (
                    <>
                      <p className="text-xl font-bold text-slate-900">{formatIDR(acct.current_balance)}</p>
                      <p className="text-[11px] text-slate-500">
                        Masuk: {formatIDR(acct.total_debit)} • Keluar: {formatIDR(acct.total_credit)}
                      </p>
                    </>
                  ) : (
                    <p className="text-xs text-slate-500">Akun aktif untuk transaksi</p>
                  )}
                </div>
              );
            })}
          </div>

          {isOwner && (
            <form onSubmit={handleCreateBank} className="bg-white rounded-xl border border-slate-200 p-5 max-w-2xl space-y-3">
              <h2 className="font-semibold text-sm">+ Tambah Akun Bank / QRIS / E-Wallet</h2>
              <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                <input required value={newCode} onChange={(e) => setNewCode(e.target.value)} placeholder="Kode (1-106)" className="rounded-lg border border-slate-300 px-3 py-2 text-sm font-mono" />
                <input required value={newName} onChange={(e) => setNewName(e.target.value)} placeholder="Nama (mis. Bank BCA / QRIS ShopeePay)" className="rounded-lg border border-slate-300 px-3 py-2 text-sm md:col-span-2" />
              </div>
              <div className="flex flex-wrap items-center gap-3">
                <input type="number" value={newOpening} onChange={(e) => setNewOpening(e.target.value)} placeholder="Saldo Awal (Rp)" className="w-48 rounded-lg border border-slate-300 px-3 py-2 text-sm" />
                <button type="submit" className="rounded-lg bg-brand-600 text-white px-5 py-2 text-xs font-semibold">Simpan</button>
              </div>
            </form>
          )}
        </div>
      )}

      {view === "transfer" && isManagerUp && (
        <form onSubmit={handleTransfer} className="bg-white rounded-xl border border-slate-200 p-5 max-w-lg space-y-3">
          <h2 className="font-semibold text-sm flex items-center gap-2">
            <ArrowRightLeft className="h-4 w-4 text-brand-600" />
            Transfer Antar Akun Kas / Bank / QRIS
          </h2>
          <select required value={fromId} onChange={(e) => setFromId(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm">
            {cashAccounts.map((a) => <option key={a.id} value={a.id}>Dari: {a.code} — {a.name}</option>)}
          </select>
          <select required value={toId} onChange={(e) => setToId(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm">
            {cashAccounts.map((a) => <option key={a.id} value={a.id}>Ke: {a.code} — {a.name}</option>)}
          </select>
          <input required type="number" min={1} value={trfAmount} onChange={(e) => setTrfAmount(e.target.value)} placeholder="Nominal Transfer (Rp)" className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
          <input value={trfNotes} onChange={(e) => setTrfNotes(e.target.value)} placeholder="Catatan (mis. Settlement QRIS DANA)" className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
          <button type="submit" className="w-full rounded-lg bg-brand-600 text-white py-2.5 text-sm font-semibold">Simpan Transfer</button>
        </form>
      )}

      {view === "coa" && (
        <div className="space-y-4">
          {["ASSET", "LIABILITY", "EQUITY", "REVENUE", "COGS", "EXPENSE"].map((type) => (
            <div key={type} className="bg-white rounded-xl border border-slate-200 p-4 overflow-x-auto">
              <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500 mb-2">{type}</h3>
              <table className="w-full text-xs">
                <tbody className="divide-y divide-slate-100">
                  {coa
                    .filter((a) => a.account_type === type)
                    .map((acct) => (
                      <tr key={acct.id}>
                        <td className="py-2 pr-3 font-mono font-bold w-24">{acct.code}</td>
                        <td className="py-2 pr-3 font-medium text-slate-800">{acct.name}</td>
                        <td className="py-2 pr-3 text-right w-40">{formatIDR(acct.opening_balance)}</td>
                        <td className="py-2 text-right w-36">
                          {isOwner && (
                            <button
                              type="button"
                              onClick={async () => {
                                const val = window.prompt(`Saldo awal ${acct.code} ${acct.name}:`, acct.opening_balance);
                                if (val === null) return;
                                const reason = window.prompt("Alasan perubahan (wajib Audit Log):");
                                if (!reason || reason.trim().length < 3) return;
                                await accountingApi.updateOpeningBalance(acct.id, val, reason.trim());
                                setMsg({ kind: "ok", text: `Saldo awal ${acct.code} diperbarui.` });
                                await loadAll();
                              }}
                              className="rounded border border-slate-300 px-2 py-1 hover:bg-slate-50"
                            >
                              Ubah Saldo
                            </button>
                          )}
                        </td>
                      </tr>
                    ))}
                </tbody>
              </table>
            </div>
          ))}
        </div>
      )}
    </AppShell>
  );
}
