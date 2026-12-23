import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { AlertTriangle, MessageCircle, Plus, Printer, ShieldAlert, ShieldCheck, Trash2 } from "lucide-react";
import { AppShell } from "../components/AppShell";
import { AutoCodeQrField } from "../components/AutoCodeQrField";
import { ContactPicker } from "../components/ContactPicker";
import { ItemPicker } from "../components/ItemPicker";
import { ListToolbar } from "../components/ListToolbar";
import { PrintModal, type PrintPayload } from "../components/PrintModal";
import { extractApiError } from "../services/apiClient";
import { accountingApi, masterApi, qrApi, ticketsApi, transactionsApi } from "../services/endpoints";
import { useAuditStore } from "../stores/auditStore";
import { useAuthStore } from "../stores/authStore";
import { useInvoiceTemplateStore } from "../stores/invoiceTemplateStore";
import type {
  ChartOfAccount,
  Contact,
  DownPaymentNote,
  ItemFull,
  PartUsageTechnician,
  PaymentMethod,
  SalesInvoice,
  TicketFull,
} from "../types/api";
import { downloadCsv } from "../utils/exportCsv";
import { exportTablePdf } from "../utils/exportPdf";
import { ADMIN_ORDER_STATUS_META, formatDateTime, formatIDR } from "../utils/format";

export type PenjualanView = "daftar" | "baru" | "uang-muka" | "retur-garansi";

interface SaleLineRow {
  id: string;
  itemId: string;
  quantity: number;
  unitPrice: string;
  warrantyDays: number;
}

function makeSaleLineRow(seed: number | string = Date.now()): SaleLineRow {
  return {
    id: `sl-${seed}-${Math.random().toString(36).slice(2, 7)}`,
    itemId: "",
    quantity: 1,
    unitPrice: "0",
    warrantyDays: 30,
  };
}

function inferPaymentMethod(acct?: ChartOfAccount): PaymentMethod {
  if (!acct) return "CASH";
  const name = acct.name.toLowerCase();
  if (name.includes("qris") || name.includes("dana") || name.includes("wallet")) return "QRIS";
  if (name.includes("bank") || name.includes("rekening") || name.includes("transfer")) return "BANK_TRANSFER";
  return "CASH";
}

export function PenjualanPage({ view }: { view: PenjualanView }) {
  const navigate = useNavigate();
  const tpl = useInvoiceTemplateStore();
  const user = useAuthStore((s) => s.user);
  const auditMode = useAuditStore((s) => s.auditMode);
  const isSpvUp =
    user?.role === "SPV" || user?.role === "MANAGER" || user?.role === "OWNER" || (auditMode && user?.role === "ADMIN_KASIR");

  const [msg, setMsg] = useState<{ kind: "ok" | "err"; text: string } | null>(null);
  const [printPayload, setPrintPayload] = useState<PrintPayload | null>(null);
  const [search, setSearch] = useState("");

  const [contacts, setContacts] = useState<Contact[]>([]);
  const [items, setItems] = useState<ItemFull[]>([]);
  const [tickets, setTickets] = useState<TicketFull[]>([]);
  const [dps, setDps] = useState<DownPaymentNote[]>([]);
  const [invoices, setInvoices] = useState<SalesInvoice[]>([]);
  const [cashAccounts, setCashAccounts] = useState<ChartOfAccount[]>([]);

  // Form Penjualan Baru
  const [saleInvoiceNo, setSaleInvoiceNo] = useState("");
  const [saleMode, setSaleMode] = useState<"servis" | "barang">("servis");
  const [rcptCode, setRcptCode] = useState("");
  const [coOrderId, setCoOrderId] = useState("");
  const [coServiceFee, setCoServiceFee] = useState("150000");
  const [coServiceWarrantyDays, setCoServiceWarrantyDays] = useState(30);
  const [coDiscount, setCoDiscount] = useState("0");
  const [posCustId, setPosCustId] = useState("");
  const [saleLines, setSaleLines] = useState<SaleLineRow[]>(() => [makeSaleLineRow(1)]);
  const [extraServisLines, setExtraServisLines] = useState<SaleLineRow[]>([]);
  const [splits, setSplits] = useState<Array<{ mode: "ACCOUNT" | "AR"; accountId: string; amount: string }>>([
    { mode: "ACCOUNT", accountId: "", amount: "150000" },
  ]);
  const [selectedTicketUsages, setSelectedTicketUsages] = useState<PartUsageTechnician[]>([]);

  // Form Uang Muka (DP)
  const [dpNumber, setDpNumber] = useState("");
  const [dpOrderId, setDpOrderId] = useState("");
  const [dpAmount, setDpAmount] = useState("100000");
  const [dpAccountId, setDpAccountId] = useState("");

  // Form Klaim Garansi (RMA)
  const [rmaInvoiceId, setRmaInvoiceId] = useState("");
  const [rmaComplaint, setRmaComplaint] = useState("");

  const loadAll = useCallback(async () => {
    try {
      const [c, it, tk, dpList, invList, cb] = await Promise.all([
        masterApi.listContacts("customer"),
        masterApi.listItems(),
        ticketsApi.list(),
        transactionsApi.listDownPayments(),
        transactionsApi.listSalesInvoices(),
        accountingApi.listCashBankAccounts(),
      ]);
      setContacts(c);
      setItems(it as ItemFull[]);
      setTickets(tk as TicketFull[]);
      setDps(dpList);
      setInvoices(invList);
      setCashAccounts(cb);

      if (cb.length > 0) {
        setDpAccountId((p) => p || cb[0].id);
        setSplits((p) => p.map((row) => (row.accountId ? row : { ...row, accountId: cb[0].id })));
      }
      if (c.length > 0) {
        setPosCustId((p) => p || (c[0].customer_id ?? ""));
      }
    } catch (err) {
      setMsg({ kind: "err", text: extractApiError(err) });
    }
  }, []);

  const fetchNextSaleNo = useCallback(async () => {
    try {
      const res = await qrApi.nextCode("sales_invoice");
      setSaleInvoiceNo(res.code);
    } catch {
      // ignore preview error
    }
  }, []);

  const fetchNextDpNo = useCallback(async () => {
    try {
      const res = await qrApi.nextCode("dp");
      setDpNumber(res.code);
    } catch {
      // ignore preview error
    }
  }, []);

  useEffect(() => {
    void loadAll();
    if (view === "baru") void fetchNextSaleNo();
    if (view === "uang-muka") void fetchNextDpNo();
  }, [loadAll, view, fetchNextSaleNo, fetchNextDpNo]);

  const activeTicket = useMemo(() => {
    if (saleMode !== "servis") return null;
    const code = rcptCode.trim().toLowerCase();
    if (code) {
      const byCode = tickets.find(
        (t) =>
          t.status !== "LUNAS" &&
          t.status !== "BATAL" &&
          (t.receipt_qr_code.toLowerCase() === code ||
            t.ticket_number.toLowerCase() === code ||
            (t.device_code ?? "").toLowerCase() === code)
      );
      if (byCode) return byCode;
    }
    if (coOrderId) {
      return tickets.find((t) => t.id === coOrderId) ?? null;
    }
    return null;
  }, [saleMode, rcptCode, coOrderId, tickets]);

  useEffect(() => {
    if (!activeTicket) {
      setSelectedTicketUsages([]);
      return;
    }
    let cancelled = false;
    const defaultFee =
      activeTicket.is_under_warranty && activeTicket.ticket_type === "GARANSI_RMA"
        ? "0"
        : String(Number(activeTicket.estimated_service_fee || 0));
    setCoServiceFee(defaultFee);
    ticketsApi
      .listPartUsages(activeTicket.id)
      .then((rows) => {
        if (!cancelled) {
          setSelectedTicketUsages(
            rows.filter((u) => u.usage_status === "RESERVED" || u.usage_status === "INSTALLED")
          );
        }
      })
      .catch(() => {
        if (!cancelled) setSelectedTicketUsages([]);
      });
    return () => {
      cancelled = true;
    };
  }, [activeTicket?.id]);

  const activeTicketDps = useMemo(
    () =>
      activeTicket
        ? dps.filter((d) => d.ticket_id === activeTicket.id && d.status === "ACTIVE")
        : [],
    [activeTicket, dps]
  );

  const servisCalc = useMemo(() => {
    const svc = Math.max(0, Number(coServiceFee || 0));
    const partsTotal = selectedTicketUsages.reduce(
      (sum, u) => sum + Number(u.unit_sell_price) * u.quantity,
      0
    );
    const extraTotal = extraServisLines.reduce(
      (sum, row) => (row.itemId ? sum + Math.max(0, Number(row.unitPrice || 0)) * Math.max(1, row.quantity) : sum),
      0
    );
    const disc = Math.max(0, Number(coDiscount || 0));
    const dpTotal = activeTicketDps.reduce((sum, d) => sum + Number(d.amount), 0);
    const grandTotal = Math.max(0, svc + partsTotal + extraTotal - disc);
    const netPayable = Math.max(0, grandTotal - dpTotal);
    return { svc, partsTotal, extraTotal, disc, dpTotal, grandTotal, netPayable };
  }, [coServiceFee, selectedTicketUsages, extraServisLines, coDiscount, activeTicketDps]);

  const barangCalc = useMemo(() => {
    const subtotal = saleLines.reduce(
      (sum, row) => (row.itemId ? sum + Math.max(0, Number(row.unitPrice || 0)) * Math.max(1, row.quantity) : sum),
      0
    );
    const disc = Math.max(0, Number(coDiscount || 0));
    const total = Math.max(0, subtotal - disc);
    return { subtotal, disc, total };
  }, [saleLines, coDiscount]);

  useEffect(() => {
    if (view !== "baru") return;
    if (saleMode === "servis" && activeTicket) {
      setSplits((prev) => {
        if (prev.length !== 1) return prev;
        const nextVal = String(servisCalc.netPayable);
        if (prev[0].amount === nextVal) return prev;
        return [{ ...prev[0], amount: nextVal }];
      });
    } else if (saleMode === "barang") {
      const nextVal = String(barangCalc.total);
      setSplits((prev) => {
        if (prev.length !== 1 || prev[0].amount === nextVal) return prev;
        return [{ ...prev[0], amount: nextVal }];
      });
    }
  }, [view, saleMode, activeTicket?.id, servisCalc.netPayable, barangCalc.total]);

  const resetSaleForm = () => {
    setRcptCode("");
    setCoOrderId("");
    setSelectedTicketUsages([]);
    setExtraServisLines([]);
    setCoServiceFee("0");
    setCoServiceWarrantyDays(30);
    setCoDiscount("0");
    setSaleLines([makeSaleLineRow()]);
    setSplits([{ mode: "ACCOUNT", accountId: cashAccounts[0]?.id ?? "", amount: "0" }]);
    void fetchNextSaleNo();
  };

  const mapRowsToExtraItems = (rows: SaleLineRow[]) =>
    rows
      .filter((r) => Boolean(r.itemId))
      .map((r) => {
        const chosen = items.find((i) => i.id === r.itemId);
        if (!chosen) return null;
        const isServiceItem = chosen.entity_type === "BARANG_SERVIS";
        return {
          item_type: isServiceItem ? ("SERVICE_FEE" as const) : ("SPAREPART" as const),
          item_id: isServiceItem ? null : chosen.id,
          description: chosen.standardized_name,
          quantity: Math.max(1, r.quantity),
          unit_price: r.unitPrice || "0",
          warranty_days: r.warrantyDays,
        };
      })
      .filter((x): x is NonNullable<typeof x> => x !== null);

  const handleSaveSale = async (after: "stay" | "close" | "new") => {
    setMsg(null);
    try {
      const payment_splits = splits
        .filter((s) => Number(s.amount || 0) > 0)
        .map((s) => {
          if (s.mode === "AR") return { payment_method: "RECEIVABLE_AR" as PaymentMethod, amount: s.amount };
          const acct = cashAccounts.find((a) => a.id === s.accountId);
          return { payment_method: inferPaymentMethod(acct), account_id: s.accountId || null, amount: s.amount };
        });

      let inv: SalesInvoice;
      if (saleMode === "servis") {
        const extra_items = mapRowsToExtraItems(extraServisLines);
        inv = await transactionsApi.checkoutSalesInvoice({
          invoice_number: saleInvoiceNo.trim() || null,
          ticket_id: !rcptCode.trim() && coOrderId ? coOrderId : null,
          receipt_qr_code: rcptCode.trim() || null,
          service_fee: coServiceFee || "0",
          service_warranty_days: coServiceWarrantyDays,
          extra_items,
          discount_amount: coDiscount || "0",
          payment_splits,
        });
      } else {
        const extra_items = mapRowsToExtraItems(saleLines);
        if (extra_items.length === 0) {
          setMsg({ kind: "err", text: "Pilih minimal 1 barang / jasa yang akan dijual." });
          return;
        }
        inv = await transactionsApi.checkoutSalesInvoice({
          invoice_number: saleInvoiceNo.trim() || null,
          customer_id: posCustId,
          service_fee: "0",
          discount_amount: coDiscount || "0",
          extra_items,
          payment_splits,
        });
      }

      await loadAll();
      if (after === "close") {
        navigate("/penjualan/daftar");
        return;
      }
      if (after === "new") resetSaleForm();
      setMsg({
        kind: "ok",
        text: `Faktur Penjualan ${inv.invoice_number} tersimpan (Potong DP: ${formatIDR(inv.dp_deducted_amount)}).`,
      });
    } catch (err) {
      setMsg({ kind: "err", text: extractApiError(err) });
    }
  };

  const handleSaveDp = async (after: "stay" | "new") => {
    setMsg(null);
    const acct = cashAccounts.find((a) => a.id === dpAccountId);
    try {
      const dp = await transactionsApi.createDownPayment({
        dp_number: dpNumber.trim() || null,
        ticket_id: dpOrderId,
        amount: dpAmount,
        payment_method: inferPaymentMethod(acct),
        account_id: dpAccountId || null,
      });
      await loadAll();
      if (after === "new") {
        setDpOrderId("");
        setDpAmount("100000");
        void fetchNextDpNo();
      }
      setMsg({ kind: "ok", text: `Uang Muka ${dp.dp_number} (${formatIDR(dp.amount)}) tersimpan.` });
    } catch (err) {
      setMsg({ kind: "err", text: extractApiError(err) });
    }
  };

  const handleSettleDp = async (dp: DownPaymentNote) => {
    const feeStr = window.prompt(
      `Uang Muka ${dp.dp_number} (${formatIDR(dp.amount)}). Biaya Cek (0 untuk Refund Penuh):`,
      "0"
    );
    if (feeStr === null) return;
    const fee = Math.max(0, Number(feeStr));
    const refund = Number(dp.amount) - fee;
    if (refund < 0) {
      setMsg({ kind: "err", text: "Biaya cek melebihi nilai uang muka." });
      return;
    }
    const acct = cashAccounts.find((a) => a.id === dpAccountId) ?? cashAccounts[0];
    try {
      await transactionsApi.settleCancelledDp(dp.id, {
        refund_amount: refund.toFixed(2),
        check_fee_amount: fee.toFixed(2),
        refund_method: inferPaymentMethod(acct),
        account_id: acct?.id ?? null,
        settlement_notes: fee === 0 ? "Refund penuh" : "Potong biaya cek",
      });
      setMsg({ kind: "ok", text: `Uang Muka ${dp.dp_number} diselesaikan.` });
      await loadAll();
    } catch (err) {
      setMsg({ kind: "err", text: extractApiError(err) });
    }
  };

  const handleVoidSales = async (inv: SalesInvoice) => {
    const reason = window.prompt(`Alasan Retur / Void Faktur ${inv.invoice_number} (wajib):`);
    if (!reason || reason.trim().length < 3) return;
    setMsg(null);
    try {
      await transactionsApi.voidSalesInvoice(inv.id, reason.trim());
      setMsg({ kind: "ok", text: `Retur/Void ${inv.invoice_number} selesai. Jurnal pembalik & stok otomatis dipulihkan.` });
      await loadAll();
    } catch (err) {
      setMsg({ kind: "err", text: extractApiError(err) });
    }
  };

  const handleCreateRma = async (e: FormEvent) => {
    e.preventDefault();
    setMsg(null);
    try {
      const rma = await ticketsApi.createRma({ parent_sales_invoice_id: rmaInvoiceId, complaint: rmaComplaint });
      setRmaComplaint("");
      setMsg({
        kind: "ok",
        text: `Klaim Garansi ${rma.ticket_number} dibuat (${rma.is_under_warranty ? "Garansi Aktif — Jasa Rp 0" : "Di Luar Garansi"}).`,
      });
      await loadAll();
    } catch (err) {
      setMsg({ kind: "err", text: extractApiError(err) });
    }
  };

  const q = search.trim().toLowerCase();
  const filteredInvoices = invoices.filter((inv) => {
    if (!q) return true;
    const cust = contacts.find((c) => c.customer_id === inv.customer_id);
    return inv.invoice_number.toLowerCase().includes(q) || (cust?.full_name ?? "").toLowerCase().includes(q);
  });

  const sellableItems = items.filter((i) => i.entity_type === "BARANG_DAGANG" || i.entity_type === "BARANG_SERVIS");
  const rmaList = tickets.filter((t) => t.ticket_type === "GARANSI_RMA");

  const metaByView = {
    daftar: { title: "Daftar Penjualan", sub: "Riwayat Sales Invoice, cetak, export PDF & desain faktur" },
    baru: { title: "Penjualan Baru", sub: "Sales Invoice dari Tanda Terima atau penjualan Sparepart, Aksesoris & Jasa" },
    "uang-muka": { title: "Uang Muka Penjualan (DP)", sub: "Penerimaan uang muka & penyelesaian pembatalan tanda terima" },
    "retur-garansi": { title: "Retur Penjualan & Garansi", sub: "Retur penjualan & klaim garansi jasa / barang (RMA)" },
  }[view];

  return (
    <AppShell title={metaByView.title} subtitle={metaByView.sub}>
      {msg && (
        <div className={`mb-4 rounded-lg px-4 py-2.5 text-sm border ${msg.kind === "ok" ? "bg-emerald-50 border-emerald-200 text-emerald-800" : "bg-rose-50 border-rose-200 text-rose-700"}`}>
          {msg.text}
        </div>
      )}

      {view === "daftar" && (
        <>
          <ListToolbar
            newLabel="Penjualan Baru"
            onNew={() => navigate("/penjualan/baru")}
            onPrint={() => window.print()}
            onExport={() =>
              downloadCsv(
                "daftar-penjualan.csv",
                ["No. Faktur", "Tanggal", "Pelanggan", "Total", "Potong DP", "Sisa Tagihan", "Status"],
                filteredInvoices.map((inv) => [
                  inv.invoice_number,
                  formatDateTime(inv.created_at),
                  contacts.find((c) => c.customer_id === inv.customer_id)?.full_name ?? "-",
                  inv.grand_total,
                  inv.dp_deducted_amount,
                  inv.net_payable_amount,
                  inv.status,
                ])
              )
            }
            onRefresh={() => void loadAll()}
            onExportPdf={() =>
              exportTablePdf({
                filename: "daftar-penjualan.pdf",
                title: "Daftar Penjualan (Sales Invoice)",
                headers: ["No. Faktur", "Tanggal", "Pelanggan", "Total", "Potong DP", "Sisa", "Status"],
                rows: filteredInvoices.map((inv) => [
                  inv.invoice_number,
                  formatDateTime(inv.created_at),
                  contacts.find((c) => c.customer_id === inv.customer_id)?.full_name ?? "-",
                  formatIDR(inv.grand_total),
                  formatIDR(inv.dp_deducted_amount),
                  formatIDR(inv.net_payable_amount),
                  inv.status,
                ]),
                companyName: tpl.companyName,
                companyAddress: tpl.companyAddress,
              })
            }
            showDesignButton
            searchValue={search}
            onSearchChange={setSearch}
            searchPlaceholder="Cari nomor faktur / pelanggan..."
          />

          <div className="print-target bg-white rounded-xl border border-slate-200 p-4 overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="text-left text-slate-500 border-b">
                  <th className="py-2 pr-2">No. Faktur</th>
                  <th className="py-2 pr-2">Tanggal</th>
                  <th className="py-2 pr-2">Pelanggan</th>
                  <th className="py-2 pr-2 text-right">Total</th>
                  <th className="py-2 pr-2 text-right">Potong DP</th>
                  <th className="py-2 pr-2">Status</th>
                  <th className="no-print py-2">Aksi</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filteredInvoices.map((inv) => {
                  const cust = contacts.find((c) => c.customer_id === inv.customer_id);
                  const tk = tickets.find((t) => t.id === inv.ticket_id);
                  return (
                    <tr key={inv.id}>
                      <td className="py-2.5 pr-2 font-mono font-bold">{inv.invoice_number}</td>
                      <td className="py-2.5 pr-2 text-slate-500 whitespace-nowrap">{formatDateTime(inv.created_at)}</td>
                      <td className="py-2.5 pr-2">{cust?.full_name ?? "-"}</td>
                      <td className="py-2.5 pr-2 text-right font-semibold">{formatIDR(inv.grand_total)}</td>
                      <td className="py-2.5 pr-2 text-right text-slate-600">{formatIDR(inv.dp_deducted_amount)}</td>
                      <td className="py-2.5 pr-2">
                        <span className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${inv.status === "VOIDED" ? "bg-rose-100 text-rose-700" : "bg-emerald-100 text-emerald-700"}`}>
                          {inv.status}
                        </span>
                      </td>
                      <td className="no-print py-2.5 flex flex-wrap gap-1">
                        <button
                          type="button"
                          onClick={() =>
                            setPrintPayload({
                              kind: "thermal-receipt",
                              invoice: inv,
                              customerName: cust?.full_name ?? "Pelanggan",
                              customerCode: cust?.customer_code ?? undefined,
                              ticketNumber: tk?.ticket_number,
                            })
                          }
                          className="rounded border border-slate-200 px-2.5 py-1 hover:bg-slate-50 flex items-center gap-1"
                        >
                          <Printer className="h-3.5 w-3.5" /> Cetak / PDF
                        </button>
                        {inv.ticket_id && (
                          <button
                            type="button"
                            onClick={async () => {
                              try {
                                const res = await ticketsApi.getWhatsappLink(inv.ticket_id!);
                                window.open(res.whatsapp_url, "_blank", "noopener,noreferrer");
                              } catch (err) {
                                setMsg({ kind: "err", text: extractApiError(err) });
                              }
                            }}
                            className="rounded border border-emerald-200 text-emerald-700 px-2 py-1 hover:bg-emerald-50 flex items-center gap-1"
                          >
                            <MessageCircle className="h-3.5 w-3.5" /> WA
                          </button>
                        )}
                      </td>
                    </tr>
                  );
                })}
                {filteredInvoices.length === 0 && (
                  <tr>
                    <td colSpan={7} className="py-6 text-center text-slate-400">
                      Belum ada faktur penjualan.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </>
      )}

      {view === "baru" && (
        <form
          onSubmit={(e: FormEvent) => {
            e.preventDefault();
            void handleSaveSale("stay");
          }}
          className="bg-white rounded-xl border border-slate-200 p-6 max-w-4xl space-y-4"
        >
          <AutoCodeQrField
            label="No. Faktur Penjualan (Otomatis)"
            value={saleInvoiceNo}
            editable={false}
            helper="Nomor terkunci otomatis & QR garansi tercetak di faktur"
          />

          <div className="grid grid-cols-2 gap-2">
            <button
              type="button"
              onClick={() => setSaleMode("servis")}
              className={`rounded-lg py-2 text-xs font-semibold border ${saleMode === "servis" ? "bg-brand-600 text-white border-brand-600" : "bg-white text-slate-700 border-slate-300"}`}
            >
              Tarik dari Tanda Terima Barang
            </button>
            <button
              type="button"
              onClick={() => setSaleMode("barang")}
              className={`rounded-lg py-2 text-xs font-semibold border ${saleMode === "barang" ? "bg-brand-600 text-white border-brand-600" : "bg-white text-slate-700 border-slate-300"}`}
            >
              Penjualan Barang Langsung
            </button>
          </div>

          {saleMode === "servis" ? (
            <>
              <input value={rcptCode} onChange={(e) => setRcptCode(e.target.value)} placeholder="Scan kode tanda terima (RCPT-...)" className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm font-mono" />
              <select value={coOrderId} onChange={(e) => setCoOrderId(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm">
                <option value="">Atau pilih Tanda Terima siap ditagih...</option>
                {tickets.filter((t) => t.status !== "LUNAS" && t.status !== "BATAL").map((t) => (
                  <option key={t.id} value={t.id}>{t.ticket_number} — {t.device_model} ({ADMIN_ORDER_STATUS_META[t.status].label})</option>
                ))}
              </select>
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <div>
                  <label className="block text-xs text-slate-600 mb-1">Biaya Jasa (Rp)</label>
                  <input type="number" min={0} value={coServiceFee} onChange={(e) => setCoServiceFee(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
                </div>
                <div>
                  <label className="block text-xs text-slate-600 mb-1">Garansi Jasa</label>
                  <select value={coServiceWarrantyDays} onChange={(e) => setCoServiceWarrantyDays(Number(e.target.value))} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm">
                    <option value={0}>Tanpa Garansi</option>
                    <option value={7}>1 Minggu (7 Hari)</option>
                    <option value={30}>1 Bulan (30 Hari)</option>
                    <option value={90}>3 Bulan (90 Hari)</option>
                  </select>
                </div>
                <div>
                  <label className="block text-xs text-slate-600 mb-1">Diskon (Rp)</label>
                  <input type="number" min={0} value={coDiscount} onChange={(e) => setCoDiscount(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
                </div>
              </div>

              {activeTicket && (
                <div className="rounded-xl bg-slate-50 border border-slate-200 p-4 space-y-2 text-xs">
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 pb-2">
                    <div>
                      <p className="font-bold text-slate-900">
                        Ringkasan Tagihan &amp; Auto-Potong DP — {activeTicket.ticket_number}
                      </p>
                      <p className="text-slate-500">
                        {activeTicket.device_model}
                        {activeTicket.is_under_warranty && activeTicket.ticket_type === "GARANSI_RMA" && (
                          <span className="ml-1.5 rounded-full bg-emerald-100 text-emerald-800 px-2 py-0.5 text-[10px] font-semibold">
                            Garansi RMA (Jasa Rp 0)
                          </span>
                        )}
                      </p>
                    </div>
                  </div>

                  {activeTicket.is_interrupted_finish && (
                    <div className="rounded-lg bg-amber-50 border border-amber-200 px-3 py-2 text-amber-900 flex items-start gap-2">
                      <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5 text-amber-600" />
                      <span>
                        <strong>Interupsi Running Test:</strong>{" "}
                        {activeTicket.interruption_reason || "Pengujian dipersingkat atas permintaan pelanggan"}{" "}
                        (akan ikut tercetak di Faktur).
                      </span>
                    </div>
                  )}

                  <div className="space-y-1">
                    <div className="flex justify-between">
                      <span className="text-slate-600">Biaya Jasa Servis</span>
                      <span className="font-medium">{formatIDR(servisCalc.svc)}</span>
                    </div>
                    {selectedTicketUsages.length > 0 && (
                      <div className="pt-1 border-t border-dashed border-slate-200 space-y-1">
                        <p className="text-[11px] font-semibold text-slate-500">Sparepart Terpasang:</p>
                        {selectedTicketUsages.map((u) => {
                          const it = items.find((x) => x.id === u.item_id);
                          return (
                            <div key={u.id} className="flex justify-between text-slate-700">
                              <span>{it?.standardized_name ?? u.item_id} × {u.quantity}</span>
                              <span className="font-medium">{formatIDR(Number(u.unit_sell_price) * u.quantity)}</span>
                            </div>
                          );
                        })}
                      </div>
                    )}
                    {servisCalc.extraTotal > 0 && (
                      <div className="flex justify-between text-slate-700">
                        <span>Barang / Aksesoris / Jasa Tambahan</span>
                        <span className="font-medium">{formatIDR(servisCalc.extraTotal)}</span>
                      </div>
                    )}
                    {servisCalc.disc > 0 && (
                      <div className="flex justify-between text-rose-700">
                        <span>Diskon</span>
                        <span>- {formatIDR(servisCalc.disc)}</span>
                      </div>
                    )}
                    <div className="flex justify-between pt-1 border-t border-slate-200 font-semibold">
                      <span>Total Tagihan</span>
                      <span>{formatIDR(servisCalc.grandTotal)}</span>
                    </div>
                    {activeTicketDps.map((dp) => (
                      <div key={dp.id} className="flex justify-between text-emerald-700 font-medium">
                        <span>Auto-Potong Nota DP #{dp.dp_number}</span>
                        <span>- {formatIDR(dp.amount)}</span>
                      </div>
                    ))}
                    <div className="flex justify-between pt-1.5 border-t-2 border-slate-300 text-sm font-bold text-brand-900">
                      <span>Sisa Tagihan Harus Dibayar</span>
                      <span>{formatIDR(servisCalc.netPayable)}</span>
                    </div>
                  </div>
                </div>
              )}

              {/* Tambahan Barang / Aksesoris / Jasa di luar unit servis (Multi-Item) */}
              <div className="space-y-2 border-t border-slate-100 pt-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <label className="text-xs font-semibold text-slate-700">
                    Barang / Aksesoris / Jasa Tambahan (Opsional, Multi-Item)
                  </label>
                  <button
                    type="button"
                    onClick={() => setExtraServisLines((prev) => [...prev, makeSaleLineRow()])}
                    className="rounded-lg border border-brand-300 bg-brand-50 hover:bg-brand-100 text-brand-700 px-2.5 py-1 text-xs font-semibold inline-flex items-center gap-1"
                  >
                    <Plus className="h-3.5 w-3.5" /> Tambah Barang / Aksesoris
                  </button>
                </div>
                {extraServisLines.length > 0 && (
                  <div className="space-y-2">
                    {extraServisLines.map((row, idx) => {
                      const lineSub = row.itemId ? Math.max(0, Number(row.unitPrice || 0)) * Math.max(1, row.quantity) : 0;
                      return (
                        <div key={row.id} className="rounded-xl border border-slate-200 bg-slate-50/70 p-3 space-y-2">
                          <div className="flex items-center justify-between gap-2">
                            <span className="text-[11px] font-bold text-slate-600">Tambahan #{idx + 1}</span>
                            <button
                              type="button"
                              onClick={() => setExtraServisLines((prev) => prev.filter((r) => r.id !== row.id))}
                              className="text-rose-600 hover:bg-rose-50 rounded p-1 text-[11px] inline-flex items-center gap-1"
                            >
                              <Trash2 className="h-3.5 w-3.5" /> Hapus
                            </button>
                          </div>
                          <ItemPicker
                            items={sellableItems}
                            value={row.itemId}
                            label="Barang / Aksesoris / Jasa"
                            onChange={(found) =>
                              setExtraServisLines((prev) =>
                                prev.map((r) =>
                                  r.id === row.id
                                    ? {
                                        ...r,
                                        itemId: found?.id ?? "",
                                        unitPrice: found ? String(found.default_sell_price) : "0",
                                        warrantyDays: found ? found.default_warranty_days || 0 : 0,
                                      }
                                    : r
                                )
                              )
                            }
                          />
                          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                            <div>
                              <label className="block text-[11px] text-slate-600 mb-0.5">Qty</label>
                              <input
                                type="number"
                                min={1}
                                value={row.quantity}
                                onChange={(e) =>
                                  setExtraServisLines((prev) =>
                                    prev.map((r) =>
                                      r.id === row.id ? { ...r, quantity: Math.max(1, Number(e.target.value)) } : r
                                    )
                                  )
                                }
                                className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-sm"
                              />
                            </div>
                            <div>
                              <label className="block text-[11px] text-slate-600 mb-0.5">Harga Satuan</label>
                              <input
                                type="number"
                                min={0}
                                value={row.unitPrice}
                                onChange={(e) =>
                                  setExtraServisLines((prev) =>
                                    prev.map((r) => (r.id === row.id ? { ...r, unitPrice: e.target.value } : r))
                                  )
                                }
                                className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-sm"
                              />
                            </div>
                            <div>
                              <label className="block text-[11px] text-slate-600 mb-0.5">Garansi</label>
                              <select
                                value={row.warrantyDays}
                                onChange={(e) =>
                                  setExtraServisLines((prev) =>
                                    prev.map((r) =>
                                      r.id === row.id ? { ...r, warrantyDays: Number(e.target.value) } : r
                                    )
                                  )
                                }
                                className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-sm"
                              >
                                <option value={0}>Tanpa Garansi</option>
                                <option value={7}>1 Minggu (7 Hari)</option>
                                <option value={30}>1 Bulan (30 Hari)</option>
                                <option value={90}>3 Bulan (90 Hari)</option>
                              </select>
                            </div>
                            <div className="flex flex-col justify-end text-right">
                              <span className="text-[10px] text-slate-500">Subtotal Baris</span>
                              <span className="text-sm font-bold text-slate-900">{formatIDR(lineSub)}</span>
                            </div>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>
            </>
          ) : (
            <>
              <ContactPicker
                role="customer"
                label="Pelanggan"
                required
                contacts={contacts}
                value={posCustId}
                onChange={(c) => setPosCustId(c?.customer_id ?? "")}
                onContactCreated={(created) => setContacts((prev) => [created, ...prev])}
                onPrintQr={(c) =>
                  setPrintPayload({
                    kind: "qr-label",
                    title: c.full_name,
                    subtitle: c.qris_payload ? `QRIS • ${c.phone}` : c.phone,
                    codeText: c.customer_code ?? "",
                    qrPath: qrApi.renderPath(c.qris_payload || c.customer_code || c.contact_key),
                    size: "40x30",
                  })
                }
              />

              <div className="space-y-2.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <label className="text-xs font-semibold text-slate-700">
                    Daftar Barang / Jasa ({saleLines.length} baris)
                  </label>
                  <button
                    type="button"
                    onClick={() => setSaleLines((prev) => [...prev, makeSaleLineRow()])}
                    className="rounded-lg border border-brand-300 bg-brand-50 hover:bg-brand-100 text-brand-700 px-3 py-1.5 text-xs font-semibold inline-flex items-center gap-1"
                  >
                    <Plus className="h-3.5 w-3.5" /> Tambah Barang / Jasa
                  </button>
                </div>

                {saleLines.map((row, idx) => {
                  const lineSub = row.itemId ? Math.max(0, Number(row.unitPrice || 0)) * Math.max(1, row.quantity) : 0;
                  return (
                    <div key={row.id} className="rounded-xl border border-slate-200 bg-slate-50/70 p-3.5 space-y-2.5">
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-bold text-slate-700">Baris Barang #{idx + 1}</span>
                        {saleLines.length > 1 && (
                          <button
                            type="button"
                            onClick={() => setSaleLines((prev) => prev.filter((r) => r.id !== row.id))}
                            className="text-rose-600 hover:bg-rose-50 rounded px-2 py-0.5 text-[11px] font-medium inline-flex items-center gap-1"
                          >
                            <Trash2 className="h-3.5 w-3.5" /> Hapus Baris
                          </button>
                        )}
                      </div>
                      <ItemPicker
                        items={sellableItems}
                        value={row.itemId}
                        label="Barang / Jasa"
                        onChange={(found) =>
                          setSaleLines((prev) =>
                            prev.map((r) =>
                              r.id === row.id
                                ? {
                                    ...r,
                                    itemId: found?.id ?? "",
                                    unitPrice: found ? String(found.default_sell_price) : "0",
                                    warrantyDays: found ? found.default_warranty_days || 0 : 0,
                                  }
                                : r
                            )
                          )
                        }
                      />
                      <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
                        <div>
                          <label className="block text-[11px] text-slate-600 mb-0.5">Qty</label>
                          <input
                            type="number"
                            min={1}
                            value={row.quantity}
                            onChange={(e) =>
                              setSaleLines((prev) =>
                                prev.map((r) =>
                                  r.id === row.id ? { ...r, quantity: Math.max(1, Number(e.target.value)) } : r
                                )
                              )
                            }
                            className="w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm"
                          />
                        </div>
                        <div>
                          <label className="block text-[11px] text-slate-600 mb-0.5">Harga Satuan (Rp)</label>
                          <input
                            type="number"
                            min={0}
                            value={row.unitPrice}
                            onChange={(e) =>
                              setSaleLines((prev) =>
                                prev.map((r) => (r.id === row.id ? { ...r, unitPrice: e.target.value } : r))
                              )
                            }
                            className="w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm"
                          />
                        </div>
                        <div>
                          <label className="block text-[11px] text-slate-600 mb-0.5">Garansi Barang</label>
                          <select
                            value={row.warrantyDays}
                            onChange={(e) =>
                              setSaleLines((prev) =>
                                prev.map((r) =>
                                  r.id === row.id ? { ...r, warrantyDays: Number(e.target.value) } : r
                                )
                              )
                            }
                            className="w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm"
                          >
                            <option value={0}>Tanpa Garansi</option>
                            <option value={7}>1 Minggu (7 Hari)</option>
                            <option value={30}>1 Bulan (30 Hari)</option>
                            <option value={90}>3 Bulan (90 Hari)</option>
                          </select>
                        </div>
                        <div className="flex flex-col justify-end text-right">
                          <span className="text-[10px] text-slate-500">Subtotal Baris</span>
                          <span className="text-sm font-bold text-slate-900">{formatIDR(lineSub)}</span>
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>

              <div className="rounded-xl bg-slate-50 border border-slate-200 p-4 space-y-2 text-xs">
                <div className="flex items-center justify-between gap-3">
                  <span className="text-slate-600">Subtotal ({saleLines.filter((r) => r.itemId).length} item terpilih)</span>
                  <span className="font-semibold text-slate-900">{formatIDR(barangCalc.subtotal)}</span>
                </div>
                <div className="flex items-center justify-between gap-3">
                  <label className="text-slate-600">Diskon Faktur (Rp)</label>
                  <input
                    type="number"
                    min={0}
                    value={coDiscount}
                    onChange={(e) => setCoDiscount(e.target.value)}
                    className="w-40 rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-right text-sm"
                  />
                </div>
                <div className="flex items-center justify-between pt-2 border-t-2 border-slate-300 text-sm font-bold text-brand-900">
                  <span>Total Tagihan Penjualan</span>
                  <span>{formatIDR(barangCalc.total)}</span>
                </div>
              </div>
            </>
          )}

          <div className="space-y-2 border-t border-slate-100 pt-3">
            <div className="flex items-center justify-between">
              <label className="text-xs font-semibold text-slate-700">Akun Penerimaan Pembayaran</label>
              <button
                type="button"
                onClick={() => setSplits((p) => [...p, { mode: "ACCOUNT", accountId: cashAccounts[0]?.id ?? "", amount: "0" }])}
                className="text-xs text-brand-600 font-semibold flex items-center gap-1"
              >
                <Plus className="h-3.5 w-3.5" /> Split Payment
              </button>
            </div>
            {splits.map((s, idx) => (
              <div key={idx} className="flex gap-2">
                <select
                  value={s.mode === "AR" ? "__AR__" : s.accountId}
                  onChange={(e) => {
                    const val = e.target.value;
                    setSplits((p) =>
                      p.map((row, i) =>
                        i === idx ? (val === "__AR__" ? { ...row, mode: "AR" } : { ...row, mode: "ACCOUNT", accountId: val }) : row
                      )
                    );
                  }}
                  className="flex-1 rounded-lg border border-slate-300 px-2.5 py-2 text-xs"
                >
                  {cashAccounts.map((a) => (
                    <option key={a.id} value={a.id}>{a.code} — {a.name}</option>
                  ))}
                  <option value="__AR__">Piutang Usaha (Korporat)</option>
                </select>
                <input
                  type="number"
                  min={0}
                  value={s.amount}
                  onChange={(e) => setSplits((p) => p.map((row, i) => (i === idx ? { ...row, amount: e.target.value } : row)))}
                  className="w-36 rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
                {splits.length > 1 && (
                  <button type="button" onClick={() => setSplits((p) => p.filter((_, i) => i !== idx))} className="p-2 text-rose-500 hover:bg-rose-50 rounded-lg">
                    <Trash2 className="h-4 w-4" />
                  </button>
                )}
              </div>
            ))}
          </div>

          <div className="flex flex-wrap justify-end gap-2 pt-3 border-t border-slate-200">
            <button type="button" onClick={() => navigate("/penjualan/daftar")} className="rounded-lg border border-slate-300 px-4 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50">
              Batal
            </button>
            <button type="submit" className="rounded-lg bg-brand-600 hover:bg-brand-700 text-white px-4 py-2 text-xs font-semibold">
              Simpan
            </button>
            <button type="button" onClick={() => void handleSaveSale("close")} className="rounded-lg bg-slate-800 hover:bg-slate-900 text-white px-4 py-2 text-xs font-semibold">
              Simpan &amp; Tutup
            </button>
            <button type="button" onClick={() => void handleSaveSale("new")} className="rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white px-4 py-2 text-xs font-semibold">
              Simpan &amp; Baru
            </button>
          </div>
        </form>
      )}

      {view === "uang-muka" && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
          <form
            onSubmit={(e: FormEvent) => {
              e.preventDefault();
              void handleSaveDp("stay");
            }}
            className="bg-white rounded-xl border border-slate-200 p-5 space-y-3 h-fit"
          >
            <h2 className="font-semibold text-sm">Penerimaan Uang Muka (DP)</h2>
            <AutoCodeQrField
              label="No. Nota DP (Otomatis)"
              value={dpNumber}
              editable={false}
              helper="Nomor nota terkunci otomatis"
            />
            <select required value={dpOrderId} onChange={(e) => setDpOrderId(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm">
              <option value="">Pilih Tanda Terima Aktif...</option>
              {tickets.filter((t) => t.status !== "LUNAS" && t.status !== "BATAL").map((t) => (
                <option key={t.id} value={t.id}>{t.ticket_number} — {t.device_model}</option>
              ))}
            </select>
            <input required type="number" min={1} value={dpAmount} onChange={(e) => setDpAmount(e.target.value)} placeholder="Nominal DP (Rp)" className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
            <select required value={dpAccountId} onChange={(e) => setDpAccountId(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm">
              {cashAccounts.map((a) => (
                <option key={a.id} value={a.id}>{a.code} — {a.name}</option>
              ))}
            </select>
            <div className="flex justify-end gap-2 pt-2">
              <button type="submit" className="rounded-lg bg-brand-600 text-white px-4 py-2 text-xs font-semibold">Simpan</button>
              <button type="button" onClick={() => void handleSaveDp("new")} className="rounded-lg bg-emerald-600 text-white px-4 py-2 text-xs font-semibold">Simpan &amp; Baru</button>
            </div>
          </form>

          <div className="lg:col-span-2 bg-white rounded-xl border border-slate-200 p-4 divide-y divide-slate-100 text-xs">
            {dps.map((dp) => {
              const tk = tickets.find((t) => t.id === dp.ticket_id);
              return (
                <div key={dp.id} className="py-2.5 flex items-center justify-between gap-2">
                  <div>
                    <p className="font-mono font-bold">{dp.dp_number}</p>
                    <p className="text-slate-600">{formatIDR(dp.amount)} • {dp.payment_method} • {dp.status}</p>
                  </div>
                  {dp.status === "ACTIVE" && tk?.status === "BATAL" && (
                    <button type="button" onClick={() => void handleSettleDp(dp)} className="rounded-lg bg-rose-600 text-white px-3 py-1.5 font-semibold">
                      Refund / Biaya Cek
                    </button>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      )}

      {view === "retur-garansi" && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          <div className="bg-white rounded-xl border border-slate-200 p-4 overflow-x-auto">
            <h2 className="font-semibold text-sm flex items-center gap-1.5 mb-3">
              <ShieldAlert className="h-4 w-4 text-rose-600" />
              Retur Penjualan (Pembatalan Faktur)
            </h2>
            <table className="w-full text-xs">
              <thead>
                <tr className="text-left text-slate-500 border-b">
                  <th className="py-2 pr-2">No. Faktur</th>
                  <th className="py-2 pr-2">Total</th>
                  <th className="py-2 pr-2">Status</th>
                  <th className="py-2">Aksi</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {invoices.map((inv) => (
                  <tr key={inv.id}>
                    <td className="py-2 pr-2 font-mono font-semibold">{inv.invoice_number}</td>
                    <td className="py-2 pr-2">{formatIDR(inv.grand_total)}</td>
                    <td className="py-2 pr-2">{inv.status}</td>
                    <td className="py-2">
                      {isSpvUp && inv.status !== "VOIDED" && (
                        <button type="button" onClick={() => void handleVoidSales(inv)} className="rounded border border-rose-300 text-rose-700 px-2.5 py-1 hover:bg-rose-50 font-semibold">
                          Retur
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="bg-white rounded-xl border border-slate-200 p-5 space-y-4">
            <form onSubmit={handleCreateRma} className="space-y-3">
              <h2 className="font-semibold text-sm flex items-center gap-1.5">
                <ShieldCheck className="h-4 w-4 text-emerald-600" />
                Klaim Garansi Jasa &amp; Barang (RMA)
              </h2>
              <select required value={rmaInvoiceId} onChange={(e) => setRmaInvoiceId(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm">
                <option value="">Pilih Faktur Asal...</option>
                {invoices.filter((i) => i.status !== "VOIDED").map((i) => (
                  <option key={i.id} value={i.id}>{i.invoice_number} — {formatIDR(i.grand_total)}</option>
                ))}
              </select>
              <textarea required value={rmaComplaint} onChange={(e) => setRmaComplaint(e.target.value)} rows={2} placeholder="Keluhan klaim garansi..." className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
              <button type="submit" className="rounded-lg bg-emerald-600 text-white px-4 py-2 text-xs font-semibold">
                Simpan Klaim Garansi
              </button>
            </form>
            {rmaList.length > 0 && (
              <div className="border-t pt-3 divide-y divide-slate-100 text-xs">
                {rmaList.map((r) => (
                  <div key={r.id} className="py-2 flex justify-between">
                    <span className="font-mono font-semibold">{r.ticket_number} ({r.device_model})</span>
                    <span className="text-slate-600">{ADMIN_ORDER_STATUS_META[r.status].label}</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      <PrintModal payload={printPayload} onClose={() => setPrintPayload(null)} />
    </AppShell>
  );
}
