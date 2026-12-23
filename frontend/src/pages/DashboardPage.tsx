import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  Bell,
  ClipboardPlus,
  FileSpreadsheet,
  List,
  PlusCircle,
} from "lucide-react";
import { AppShell } from "../components/AppShell";
import { accountingApi, masterApi, ticketsApi, transactionsApi } from "../services/endpoints";
import { useAuthStore } from "../stores/authStore";
import type {
  BalanceSheetReport,
  CashBankBalanceRow,
  IncomeStatementReport,
  ItemFull,
  PurchaseInvoice,
  RecurringExpense,
  SalesInvoice,
  TicketFull,
} from "../types/api";
import { ADMIN_ORDER_STATUS_META, formatDateTime, formatIDR } from "../utils/format";

export function DashboardPage() {
  const user = useAuthStore((s) => s.user);
  const isOwner = user?.role === "OWNER";
  const isManagerUp = user?.role === "MANAGER" || user?.role === "OWNER";

  const [tickets, setTickets] = useState<TicketFull[]>([]);
  const [invoices, setInvoices] = useState<SalesInvoice[]>([]);
  const [purchases, setPurchases] = useState<PurchaseInvoice[]>([]);
  const [items, setItems] = useState<ItemFull[]>([]);
  const [reminders, setReminders] = useState<RecurringExpense[]>([]);
  const [bankBalances, setBankBalances] = useState<CashBankBalanceRow[]>([]);
  const [income, setIncome] = useState<IncomeStatementReport | null>(null);
  const [balanceSheet, setBalanceSheet] = useState<BalanceSheetReport | null>(null);

  const loadAll = useCallback(async () => {
    const [tk, inv, pb, it, rem] = await Promise.all([
      ticketsApi.list(),
      transactionsApi.listSalesInvoices(),
      transactionsApi.listPurchaseInvoices(),
      masterApi.listItems(),
      transactionsApi.listDueRecurringReminders(),
    ]);
    setTickets(tk as TicketFull[]);
    setInvoices(inv);
    setPurchases(pb);
    setItems(it as ItemFull[]);
    setReminders(rem);

    if (isManagerUp) {
      setBankBalances(await accountingApi.getCashBankBalances().catch(() => []));
    }
    if (isOwner) {
      const [inc, bs] = await Promise.all([
        accountingApi.getIncomeStatement().catch(() => null),
        accountingApi.getBalanceSheet().catch(() => null),
      ]);
      setIncome(inc);
      setBalanceSheet(bs);
    }
  }, [isManagerUp, isOwner]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const activeOrders = tickets.filter((t) => t.status !== "LUNAS" && t.status !== "BATAL");
  const untouchedOrders = tickets.filter((t) => t.status === "MASUK");
  const readyToBill = tickets.filter((t) => t.status === "SELESAI");
  const payablePurchases = purchases.filter((p) => p.status === "POSTED" && p.payment_method === "CREDIT_AP");
  const totalPayable = payablePurchases.reduce((acc, p) => acc + Number(p.total_amount), 0);
  const totalCashBank = bankBalances.reduce((acc, b) => acc + Number(b.current_balance), 0);
  const lowStockCount = items.filter(
    (i) => i.entity_type === "BARANG_DAGANG" && i.min_stock_alert > 0 && i.stock_available <= i.min_stock_alert
  ).length;

  return (
    <AppShell
      title="Dashboard"
      subtitle="Overview Servis, Utang Pembelian, Kas & Bank, serta Pintasan Utama"
    >
      {reminders.length > 0 && (
        <div className="mb-4 rounded-xl bg-amber-50 border border-amber-200 px-4 py-3 flex items-start gap-2.5 text-xs text-amber-900">
          <Bell className="h-4 w-4 text-amber-600 shrink-0 mt-0.5" />
          <div>
            <p className="font-bold">Pengingat Tagihan Rutin (H-3)</p>
            <p>
              {reminders
                .map((r) => `${r.name} (tgl ${r.due_day_of_month}, ~${formatIDR(r.estimated_amount)})`)
                .join(" • ")}
            </p>
          </div>
        </div>
      )}

      {/* 1. OVERVIEW KPI DI PALING ATAS */}
      <div className={`grid grid-cols-2 gap-3 mb-5 ${isOwner ? "lg:grid-cols-5" : "lg:grid-cols-4"}`}>
        <Link
          to="/servis/tanda-terima"
          className="bg-white hover:border-brand-400 rounded-xl border border-slate-200 p-4 transition"
        >
          <p className="text-xs text-slate-500">Servis Aktif</p>
          <p className="text-2xl font-bold text-slate-900 mt-1">{activeOrders.length}</p>
          <p className="text-[11px] text-emerald-600 mt-0.5">{readyToBill.length} siap ditagih</p>
        </Link>

        <Link
          to="/servis/tanda-terima"
          className="bg-white hover:border-amber-400 rounded-xl border border-slate-200 p-4 transition"
        >
          <p className="text-xs text-slate-500">Belum Dikerjakan</p>
          <p className="text-2xl font-bold text-amber-600 mt-1">{untouchedOrders.length}</p>
          <p className="text-[11px] text-slate-500 mt-0.5">menunggu antrean</p>
        </Link>

        <Link
          to="/pembelian/daftar"
          className="bg-white hover:border-rose-400 rounded-xl border border-slate-200 p-4 transition"
        >
          <p className="text-xs text-slate-500">Utang Pembelian</p>
          <p className="text-lg font-bold text-rose-600 mt-1 truncate">{formatIDR(totalPayable)}</p>
          <p className="text-[11px] text-slate-500 mt-0.5">{payablePurchases.length} faktur tempo</p>
        </Link>

        {isManagerUp ? (
          <Link
            to="/akun-bank/kas-bank"
            className="bg-white hover:border-brand-400 rounded-xl border border-slate-200 p-4 transition"
          >
            <p className="text-xs text-slate-500">Saldo Kas &amp; Bank</p>
            <p className="text-lg font-bold text-brand-700 mt-1 truncate">{formatIDR(totalCashBank)}</p>
            <p className="text-[11px] text-slate-500 mt-0.5">{bankBalances.length} akun aktif</p>
          </Link>
        ) : (
          <Link
            to="/barang-jasa/daftar"
            className="bg-white hover:border-amber-400 rounded-xl border border-slate-200 p-4 transition"
          >
            <p className="text-xs text-slate-500">Stok Menipis</p>
            <p className="text-2xl font-bold text-amber-600 mt-1">{lowStockCount}</p>
            <p className="text-[11px] text-slate-500 mt-0.5">item perlu order</p>
          </Link>
        )}

        {isOwner && (
          <Link
            to="/laporan/laba-rugi"
            className="bg-brand-900 text-white rounded-xl p-4 hover:bg-brand-800 transition col-span-2 lg:col-span-1"
          >
            <p className="text-xs text-blue-200">Laba Bersih</p>
            <p className="text-lg font-bold mt-1 truncate">{formatIDR(income?.net_profit ?? 0)}</p>
            <p className="text-[11px] text-emerald-300 mt-0.5">
              Neraca: {balanceSheet?.is_balanced ? "Seimbang" : "Cek"}
            </p>
          </Link>
        )}
      </div>

      {/* 2. PINTASAN TRANSAKSI UTAMA: Tanda Terima Baru di awal berjejer */}
      <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-5 gap-3 mb-6">
        <Link
          to="/servis/baru"
          className="rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white p-3.5 flex items-center gap-2.5 shadow-sm transition"
        >
          <ClipboardPlus className="h-5 w-5 shrink-0" />
          <div className="min-w-0">
            <p className="text-xs font-bold truncate">+ Tanda Terima Baru</p>
            <p className="text-[10px] text-emerald-100 truncate">Terima unit servis</p>
          </div>
        </Link>

        <Link
          to="/penjualan/baru"
          className="rounded-xl bg-brand-600 hover:bg-brand-700 text-white p-3.5 flex items-center gap-2.5 shadow-sm transition"
        >
          <PlusCircle className="h-5 w-5 shrink-0" />
          <div className="min-w-0">
            <p className="text-xs font-bold truncate">+ Penjualan Baru</p>
            <p className="text-[10px] text-blue-100 truncate">Faktur servis / barang</p>
          </div>
        </Link>

        <Link
          to="/pembelian/baru"
          className="rounded-xl bg-slate-800 hover:bg-slate-900 text-white p-3.5 flex items-center gap-2.5 shadow-sm transition"
        >
          <PlusCircle className="h-5 w-5 shrink-0" />
          <div className="min-w-0">
            <p className="text-xs font-bold truncate">+ Pembelian Baru</p>
            <p className="text-[10px] text-slate-300 truncate">Stok / operasional</p>
          </div>
        </Link>

        <Link
          to="/penjualan/daftar"
          className="rounded-xl bg-white hover:border-brand-400 border border-slate-200 p-3.5 flex items-center gap-2.5 transition"
        >
          <List className="h-5 w-5 text-brand-600 shrink-0" />
          <div className="min-w-0">
            <p className="text-xs font-bold text-slate-900 truncate">Daftar Penjualan</p>
            <p className="text-[10px] text-slate-500 truncate">{invoices.length} faktur</p>
          </div>
        </Link>

        <Link
          to="/pembelian/daftar"
          className="rounded-xl bg-white hover:border-brand-400 border border-slate-200 p-3.5 flex items-center gap-2.5 transition"
        >
          <FileSpreadsheet className="h-5 w-5 text-amber-600 shrink-0" />
          <div className="min-w-0">
            <p className="text-xs font-bold text-slate-900 truncate">Daftar Pembelian</p>
            <p className="text-[10px] text-slate-500 truncate">{purchases.length} faktur</p>
          </div>
        </Link>
      </div>

      {/* 3. RINGKASAN SERVIS AKTIF & KAS BANK */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <div className="lg:col-span-2 bg-white rounded-xl border border-slate-200 p-5">
          <div className="flex items-center justify-between mb-3">
            <h2 className="font-semibold text-sm text-slate-900">Servis Aktif Terbaru</h2>
            <div className="flex items-center gap-3 text-xs">
              <Link to="/servis/history" className="text-slate-600 font-medium hover:underline">
                History
              </Link>
              <Link to="/servis/tanda-terima" className="text-brand-600 font-semibold hover:underline">
                Semua Aktif
              </Link>
            </div>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="text-left text-slate-500 border-b border-slate-200">
                  <th className="py-2 pr-2">No. Tanda Terima</th>
                  <th className="py-2 pr-2">Perangkat</th>
                  <th className="py-2 pr-2">Tanggal</th>
                  <th className="py-2">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {activeOrders.slice(0, 8).map((t) => (
                  <tr key={t.id}>
                    <td className="py-2.5 pr-2 font-mono font-semibold text-slate-800">{t.ticket_number}</td>
                    <td className="py-2.5 pr-2 text-slate-700">{t.device_model}</td>
                    <td className="py-2.5 pr-2 text-slate-500 whitespace-nowrap">{formatDateTime(t.created_at)}</td>
                    <td className="py-2.5">
                      <span className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${ADMIN_ORDER_STATUS_META[t.status].badgeClass}`}>
                        {ADMIN_ORDER_STATUS_META[t.status].label}
                      </span>
                    </td>
                  </tr>
                ))}
                {activeOrders.length === 0 && (
                  <tr>
                    <td colSpan={4} className="py-6 text-center text-slate-400">
                      Tidak ada servis aktif saat ini.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-5 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="font-semibold text-sm text-slate-900">Kas &amp; Bank</h2>
            <Link to="/akun-bank/kas-bank" className="text-xs font-medium text-brand-600 hover:underline">
              Kelola
            </Link>
          </div>
          {isManagerUp ? (
            <div className="space-y-2">
              {bankBalances.map((b) => (
                <div key={b.id} className="rounded-lg bg-slate-50 border border-slate-100 p-3 flex items-center justify-between gap-2 text-xs">
                  <div className="min-w-0">
                    <p className="font-semibold text-slate-800 truncate">{b.name}</p>
                    <p className="text-[10px] font-mono text-slate-500">{b.code}</p>
                  </div>
                  <p className="font-bold text-slate-900 whitespace-nowrap">{formatIDR(b.current_balance)}</p>
                </div>
              ))}
            </div>
          ) : (
            <p className="text-xs text-slate-500">
              Kelola akun pembayaran (Tunai, Bank, QRIS Bank, QRIS DANA, E-Wallet) pada menu Akun &amp; Bank.
            </p>
          )}
        </div>
      </div>
    </AppShell>
  );
}
