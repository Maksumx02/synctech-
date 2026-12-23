import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { Check, PackageCheck, Plus, Printer, QrCode, ShieldAlert, Trash2, X } from "lucide-react";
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
  ItemFull,
  PartRequest,
  PaymentMethod,
  PurchaseInvoice,
  PurchaseInvoiceType,
  PurchaseOrder,
  RecurringExpense,
} from "../types/api";
import { downloadCsv } from "../utils/exportCsv";
import { exportTablePdf } from "../utils/exportPdf";
import { formatDateTime, formatIDR } from "../utils/format";

export type PembelianView = "daftar" | "baru" | "po" | "retur";

interface PurchaseLineRow {
  id: string;
  itemId: string;
  quantity: number;
  unitPrice: string;
}

function makePurchaseLineRow(seed: number | string = Date.now()): PurchaseLineRow {
  return {
    id: `pl-${seed}-${Math.random().toString(36).slice(2, 7)}`,
    itemId: "",
    quantity: 1,
    unitPrice: "0",
  };
}

function inferPurchaseMethod(acct?: ChartOfAccount): PaymentMethod {
  if (!acct) return "CASH";
  const name = acct.name.toLowerCase();
  if (name.includes("qris") || name.includes("dana") || name.includes("wallet")) return "QRIS";
  if (name.includes("bank") || name.includes("rekening") || name.includes("transfer")) return "BANK_TRANSFER";
  return "CASH";
}

export function PembelianPage({ view }: { view: PembelianView }) {
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const tpl = useInvoiceTemplateStore();
  const user = useAuthStore((s) => s.user);
  const auditMode = useAuditStore((s) => s.auditMode);
  const isSpvUp =
    user?.role === "SPV" || user?.role === "MANAGER" || user?.role === "OWNER" || (auditMode && user?.role === "ADMIN_KASIR");
  const isManagerUp = user?.role === "MANAGER" || user?.role === "OWNER";

  const [msg, setMsg] = useState<{ kind: "ok" | "err"; text: string } | null>(null);
  const [printPayload, setPrintPayload] = useState<PrintPayload | null>(null);
  const [search, setSearch] = useState("");

  const [orders, setOrders] = useState<PurchaseOrder[]>([]);
  const [partRequests, setPartRequests] = useState<PartRequest[]>([]);
  const [invoices, setInvoices] = useState<PurchaseInvoice[]>([]);
  const [contacts, setContacts] = useState<Contact[]>([]);
  const [items, setItems] = useState<ItemFull[]>([]);
  const [cashAccounts, setCashAccounts] = useState<ChartOfAccount[]>([]);
  const [coa, setCoa] = useState<ChartOfAccount[]>([]);
  const [schedules, setSchedules] = useState<RecurringExpense[]>([]);

  // Form Pembelian Baru
  const [pbInvoiceNo, setPbInvoiceNo] = useState("");
  const [pbType, setPbType] = useState<PurchaseInvoiceType>("SPAREPART_INVENTORY");
  const [pbSupId, setPbSupId] = useState("");
  const [purchaseLines, setPurchaseLines] = useState<PurchaseLineRow[]>(() => [makePurchaseLineRow(1)]);
  const [pbShip, setPbShip] = useState("0");
  const [pbIsCredit, setPbIsCredit] = useState(false);
  const [pbAccountId, setPbAccountId] = useState("");
  const [pbWarrantyLabel, setPbWarrantyLabel] = useState("Tanpa Garansi");
  const [pbNotes, setPbNotes] = useState("");
  const [linkedPoId, setLinkedPoId] = useState("");
  const [lastApprovedQr, setLastApprovedQr] = useState<{
    poNumber: string;
    partName: string;
    codes: string[];
  } | null>(null);

  // Jadwal rutin H-3
  const [schName, setSchName] = useState("");
  const [schDay, setSchDay] = useState(20);
  const [schAmt, setSchAmt] = useState("300000");
  const [schItemId, setSchItemId] = useState("");
  const [schExpAcctId, setSchExpAcctId] = useState("");

  const loadAll = useCallback(async () => {
    try {
      const [po, pr, inv, supContacts, it, cb, accounts, sch] = await Promise.all([
        transactionsApi.listPurchaseOrders(),
        ticketsApi.listAllPartRequests(),
        transactionsApi.listPurchaseInvoices(),
        masterApi.listContacts("supplier"),
        masterApi.listItems(),
        accountingApi.listCashBankAccounts(),
        accountingApi.listCoa(),
        transactionsApi.listRecurringExpenses(),
      ]);
      setOrders(po);
      setPartRequests(pr);
      setInvoices(inv);
      setContacts(supContacts);
      setItems(it as ItemFull[]);
      setCashAccounts(cb);
      setCoa(accounts);
      setSchedules(sch);
      if (cb.length > 0) setPbAccountId((p) => p || cb[0].id);
    } catch (err) {
      setMsg({ kind: "err", text: extractApiError(err) });
    }
  }, []);

  const fetchNextPbNo = useCallback(async () => {
    try {
      const res = await qrApi.nextCode("purchase_invoice");
      setPbInvoiceNo(res.code);
    } catch {
      // ignore preview error
    }
  }, []);

  useEffect(() => {
    void loadAll();
    if (view === "baru") void fetchNextPbNo();
  }, [loadAll, view, fetchNextPbNo]);

  useEffect(() => {
    if (view !== "baru") return;
    const poParam = searchParams.get("po");
    if (!poParam || orders.length === 0) return;
    const po = orders.find((o) => o.id === poParam);
    if (!po || po.id === linkedPoId) return;
    setLinkedPoId(po.id);
    setPbType("SPAREPART_INVENTORY");
    if (po.supplier_id) setPbSupId(po.supplier_id);
    if (po.items.length > 0) {
      setPurchaseLines(
        po.items.map((it, idx) => ({
          id: `po-line-${idx}-${it.id}`,
          itemId: it.item_id ?? "",
          quantity: it.quantity || 1,
          unitPrice: String(it.estimated_unit_cost || "0"),
        }))
      );
    }
    setMsg({ kind: "ok", text: `Data Pesanan Pembelian ${po.po_number} (${po.items.length} baris) dimuat otomatis.` });
  }, [view, searchParams, orders, linkedPoId]);

  const resetForm = () => {
    setLinkedPoId("");
    setPurchaseLines([makePurchaseLineRow()]);
    setPbShip("0");
    setPbWarrantyLabel("Tanpa Garansi");
    setPbNotes("");
    setPbIsCredit(false);
    if (searchParams.get("po")) setSearchParams({});
    void fetchNextPbNo();
  };

  const purchaseCalc = useMemo(() => {
    const subtotals = purchaseLines.map((row) =>
      row.itemId ? Math.max(0, Number(row.unitPrice || 0)) * Math.max(1, row.quantity) : 0
    );
    const subtotal = subtotals.reduce((s, x) => s + x, 0);
    const shipping = pbType === "SPAREPART_INVENTORY" ? Math.max(0, Number(pbShip || 0)) : 0;
    const allocatedShip: number[] = [];
    let running = 0;
    const activeIndices = purchaseLines
      .map((r, i) => (r.itemId ? i : -1))
      .filter((i) => i >= 0);
    const lastActive = activeIndices.length > 0 ? activeIndices[activeIndices.length - 1] : -1;

    purchaseLines.forEach((row, idx) => {
      if (!row.itemId || shipping <= 0 || activeIndices.length === 0) {
        allocatedShip.push(0);
        return;
      }
      if (idx === lastActive) {
        allocatedShip.push(Math.max(0, Math.round((shipping - running) * 100) / 100));
        return;
      }
      const share =
        subtotal > 0
          ? Math.round((shipping * (subtotals[idx] / subtotal)) * 100) / 100
          : Math.round((shipping / activeIndices.length) * 100) / 100;
      running += share;
      allocatedShip.push(share);
    });

    return { subtotals, subtotal, shipping, allocatedShip, total: subtotal + shipping };
  }, [purchaseLines, pbShip, pbType]);

  const handleSavePurchase = async (after: "stay" | "close" | "new") => {
    setMsg(null);
    const validLines = purchaseLines.filter((r) => Boolean(r.itemId) && r.quantity >= 1);
    if (validLines.length === 0) {
      setMsg({ kind: "err", text: "Pilih minimal 1 barang / item pembelian." });
      return;
    }
    const acct = cashAccounts.find((a) => a.id === pbAccountId);
    const combinedNotes = [
      pbWarrantyLabel !== "Tanpa Garansi" ? `[Garansi Pemasok: ${pbWarrantyLabel}]` : "",
      pbNotes.trim(),
    ]
      .filter(Boolean)
      .join(" ");
    try {
      const inv = await transactionsApi.createPurchaseInvoice({
        invoice_number: pbInvoiceNo.trim() || null,
        invoice_type: pbType,
        supplier_id: pbSupId || null,
        purchase_order_id: linkedPoId || null,
        payment_method: pbIsCredit ? "CREDIT_AP" : inferPurchaseMethod(acct),
        account_id: pbIsCredit ? null : pbAccountId || null,
        shipping_cost: pbType === "SPAREPART_INVENTORY" ? pbShip : "0",
        notes: combinedNotes || undefined,
        items: validLines.map((r) => ({
          item_id: r.itemId,
          quantity: Math.max(1, r.quantity),
          unit_price: r.unitPrice || "0",
        })),
      });
      await loadAll();
      if (after === "close") {
        navigate("/pembelian/daftar");
        return;
      }
      if (after === "new") resetForm();
      setMsg({ kind: "ok", text: `Faktur Pembelian ${inv.invoice_number} (${formatIDR(inv.total_amount)}) tersimpan.` });
    } catch (err) {
      setMsg({ kind: "err", text: extractApiError(err) });
    }
  };

  const handleApprovePr = async (req: PartRequest) => {
    const cost = window.prompt(`Estimasi harga beli satuan untuk ${req.standardized_part_name}:`, "0");
    if (cost === null) return;
    setMsg(null);
    try {
      const res = await ticketsApi.approvePartRequest(req.id, {
        supplier_id: contacts[0]?.supplier_id ?? null,
        estimated_unit_cost: cost || "0",
      });
      setLastApprovedQr({
        poNumber: res.purchase_order_number,
        partName: req.standardized_part_name,
        codes: res.generated_qr_codes,
      });
      setMsg({
        kind: "ok",
        text: `Persetujuan berhasil. PO ${res.purchase_order_number} & ${res.generated_qr_codes.length} stiker QR barang otomatis terbit.`,
      });
      await loadAll();
    } catch (err) {
      setMsg({ kind: "err", text: extractApiError(err) });
    }
  };

  const handleVoidPurchase = async (inv: PurchaseInvoice) => {
    const reason = window.prompt(`Alasan Retur / Void Faktur Pembelian ${inv.invoice_number} (wajib):`);
    if (!reason || reason.trim().length < 3) return;
    setMsg(null);
    try {
      await transactionsApi.voidPurchaseInvoice(inv.id, reason.trim());
      setMsg({ kind: "ok", text: `Retur/Void ${inv.invoice_number} selesai.` });
      await loadAll();
    } catch (err) {
      setMsg({ kind: "err", text: extractApiError(err) });
    }
  };

  const handleAddSchedule = async (e: FormEvent) => {
    e.preventDefault();
    setMsg(null);
    try {
      await transactionsApi.createRecurringExpense({
        name: schName,
        due_day_of_month: schDay,
        reminder_days_before: 3,
        estimated_amount: schAmt,
        item_id: schItemId,
        expense_account_id: schExpAcctId,
      });
      setSchName("");
      setMsg({ kind: "ok", text: "Jadwal pengingat rutin (H-3) ditambahkan." });
      await loadAll();
    } catch (err) {
      setMsg({ kind: "err", text: extractApiError(err) });
    }
  };

  const filteredItems = items.filter((i) =>
    pbType === "SPAREPART_INVENTORY"
      ? i.entity_type === "BARANG_DAGANG"
      : i.entity_type === "BARANG_OPERASIONAL"
  );
  const opItems = items.filter((i) => i.entity_type === "BARANG_OPERASIONAL");
  const expenseAccounts = coa.filter((a) => a.account_type === "EXPENSE");
  const pendingApprovals = partRequests.filter((r) => r.status === "REQUESTED" || r.status === "CUSTOMER_CONFIRMED");

  const q = search.trim().toLowerCase();
  const filteredInvoices = invoices.filter((inv) => {
    if (!q) return true;
    const sup = contacts.find((c) => c.supplier_id === inv.supplier_id);
    return inv.invoice_number.toLowerCase().includes(q) || (sup?.full_name ?? "").toLowerCase().includes(q);
  });

  const metaByView = {
    daftar: { title: "Daftar Pembelian", sub: "Riwayat pembelian barang dagang & beban operasional" },
    baru: { title: "Pembelian Baru", sub: "Pembelian persediaan (+ ongkir proporsional HPP) atau beban operasional" },
    po: { title: "Pesanan Pembelian (PO)", sub: "Persetujuan permintaan sparepart & daftar PO" },
    retur: { title: "Retur & Garansi Pemasok", sub: "Retur pembelian & klaim garansi barang ke pemasok (SPV+)" },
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
            newLabel="Pembelian Baru"
            onNew={() => navigate("/pembelian/baru")}
            onPrint={() => window.print()}
            onExport={() =>
              downloadCsv(
                "daftar-pembelian.csv",
                ["No. Faktur", "Tanggal", "Pemasok", "Tipe", "Total", "Status"],
                filteredInvoices.map((inv) => [
                  inv.invoice_number,
                  inv.invoice_date,
                  contacts.find((c) => c.supplier_id === inv.supplier_id)?.full_name ?? "-",
                  inv.invoice_type,
                  inv.total_amount,
                  inv.status,
                ])
              )
            }
            onRefresh={() => void loadAll()}
            onExportPdf={() =>
              exportTablePdf({
                filename: "daftar-pembelian.pdf",
                title: "Daftar Pembelian",
                headers: ["No. Faktur", "Tanggal", "Pemasok", "Tipe", "Total", "Status"],
                rows: filteredInvoices.map((inv) => [
                  inv.invoice_number,
                  inv.invoice_date,
                  contacts.find((c) => c.supplier_id === inv.supplier_id)?.full_name ?? "-",
                  inv.invoice_type,
                  formatIDR(inv.total_amount),
                  inv.status,
                ]),
                companyName: tpl.companyName,
                companyAddress: tpl.companyAddress,
              })
            }
            showDesignButton
            searchValue={search}
            onSearchChange={setSearch}
            searchPlaceholder="Cari nomor faktur / pemasok..."
          />

          <div className="print-target bg-white rounded-xl border border-slate-200 p-4 overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="text-left text-slate-500 border-b">
                  <th className="py-2 pr-2">No. Faktur</th>
                  <th className="py-2 pr-2">Tanggal</th>
                  <th className="py-2 pr-2">Pemasok</th>
                  <th className="py-2 pr-2">Tipe</th>
                  <th className="py-2 pr-2 text-right">Total</th>
                  <th className="py-2 pr-2">Status</th>
                  <th className="no-print py-2">Aksi</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filteredInvoices.map((inv) => {
                  const sup = contacts.find((c) => c.supplier_id === inv.supplier_id);
                  return (
                    <tr key={inv.id}>
                      <td className="py-2.5 pr-2 font-mono font-bold">{inv.invoice_number}</td>
                      <td className="py-2.5 pr-2 text-slate-500">{inv.invoice_date}</td>
                      <td className="py-2.5 pr-2">{sup?.full_name ?? "-"}</td>
                      <td className="py-2.5 pr-2">{inv.invoice_type}</td>
                      <td className="py-2.5 pr-2 text-right font-semibold">{formatIDR(inv.total_amount)}</td>
                      <td className="py-2.5 pr-2">{inv.status}</td>
                      <td className="no-print py-2.5">
                        <button
                          type="button"
                          onClick={() =>
                            setPrintPayload({
                              kind: "purchase-invoice",
                              invoice: inv,
                              supplierName: sup?.full_name ?? "-",
                            })
                          }
                          className="rounded border border-slate-200 px-2.5 py-1 hover:bg-slate-50 flex items-center gap-1"
                        >
                          <Printer className="h-3.5 w-3.5" /> Cetak / PDF
                        </button>
                      </td>
                    </tr>
                  );
                })}
                {filteredInvoices.length === 0 && (
                  <tr>
                    <td colSpan={7} className="py-6 text-center text-slate-400">
                      Belum ada faktur pembelian.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </>
      )}

      {view === "baru" && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
          <form
            onSubmit={(e: FormEvent) => {
              e.preventDefault();
              void handleSavePurchase("stay");
            }}
            className="lg:col-span-2 bg-white rounded-xl border border-slate-200 p-6 space-y-4 h-fit"
          >
            <AutoCodeQrField
              label="No. Faktur Pembelian (Otomatis)"
              value={pbInvoiceNo}
              editable={false}
              helper="Nomor terkunci otomatis & QR arsip pembelian"
            />

            {linkedPoId && (
              <div className="rounded-lg bg-sky-50 border border-sky-200 px-3 py-2 flex items-center justify-between gap-2 text-xs text-sky-900">
                <span>
                  Terhubung ke Pesanan Pembelian:{" "}
                  <strong className="font-mono">
                    {orders.find((o) => o.id === linkedPoId)?.po_number ?? linkedPoId}
                  </strong>{" "}
                  (saat disimpan, PO otomatis RECEIVED &amp; stiker QR aktif).
                </span>
                <button
                  type="button"
                  onClick={() => {
                    setLinkedPoId("");
                    setSearchParams({});
                  }}
                  className="text-sky-700 hover:underline font-semibold shrink-0"
                >
                  Lepas
                </button>
              </div>
            )}

            <div className="grid grid-cols-2 gap-2">
              <button
                type="button"
                onClick={() => { setPbType("SPAREPART_INVENTORY"); setPurchaseLines([makePurchaseLineRow()]); }}
                className={`rounded-lg py-2 text-xs font-semibold border ${pbType === "SPAREPART_INVENTORY" ? "bg-brand-600 text-white border-brand-600" : "bg-white text-slate-700 border-slate-300"}`}
              >
                Barang Dagang (Persediaan)
              </button>
              <button
                type="button"
                onClick={() => { setPbType("OPERATIONAL_EXPENSE"); setPurchaseLines([makePurchaseLineRow()]); }}
                className={`rounded-lg py-2 text-xs font-semibold border ${pbType === "OPERATIONAL_EXPENSE" ? "bg-brand-600 text-white border-brand-600" : "bg-white text-slate-700 border-slate-300"}`}
              >
                Beban Operasional / Rutin
              </button>
            </div>

            <div className="space-y-3">
              <ContactPicker
                role="supplier"
                label="Pemasok (opsional)"
                contacts={contacts}
                value={pbSupId}
                onChange={(c) => setPbSupId(c?.supplier_id ?? "")}
                onContactCreated={(created) => setContacts((prev) => [created, ...prev])}
                onPrintQr={(c) =>
                  setPrintPayload({
                    kind: "qr-label",
                    title: c.full_name,
                    subtitle: c.qris_payload ? `QRIS • ${c.phone}` : c.phone,
                    codeText: c.supplier_code ?? "",
                    qrPath: qrApi.renderPath(c.qris_payload || c.supplier_code || c.contact_key),
                    size: "40x30",
                  })
                }
              />

              <div className="space-y-2.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <label className="text-xs font-semibold text-slate-700">
                    Daftar {pbType === "SPAREPART_INVENTORY" ? "Barang Dagang" : "Item Operasional / Rutin"} ({purchaseLines.length} baris)
                  </label>
                  <button
                    type="button"
                    onClick={() => setPurchaseLines((prev) => [...prev, makePurchaseLineRow()])}
                    className="rounded-lg border border-brand-300 bg-brand-50 hover:bg-brand-100 text-brand-700 px-3 py-1.5 text-xs font-semibold inline-flex items-center gap-1"
                  >
                    <Plus className="h-3.5 w-3.5" /> Tambah Barang / Item
                  </button>
                </div>

                {purchaseLines.map((row, idx) => {
                  const sub = purchaseCalc.subtotals[idx] ?? 0;
                  const shipAlloc = purchaseCalc.allocatedShip[idx] ?? 0;
                  const effHppUnit = row.quantity > 0 ? (sub + shipAlloc) / row.quantity : 0;
                  return (
                    <div key={row.id} className="rounded-xl border border-slate-200 bg-slate-50/70 p-3.5 space-y-2.5">
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-bold text-slate-700">Baris Item #{idx + 1}</span>
                        {purchaseLines.length > 1 && (
                          <button
                            type="button"
                            onClick={() => setPurchaseLines((prev) => prev.filter((r) => r.id !== row.id))}
                            className="text-rose-600 hover:bg-rose-50 rounded px-2 py-0.5 text-[11px] font-medium inline-flex items-center gap-1"
                          >
                            <Trash2 className="h-3.5 w-3.5" /> Hapus Baris
                          </button>
                        )}
                      </div>
                      <ItemPicker
                        items={filteredItems}
                        value={row.itemId}
                        label={pbType === "SPAREPART_INVENTORY" ? "Barang Dagang" : "Item Operasional / Rutin"}
                        onChange={(it) =>
                          setPurchaseLines((prev) =>
                            prev.map((r) =>
                              r.id === row.id
                                ? {
                                    ...r,
                                    itemId: it?.id ?? "",
                                    unitPrice: it && Number(r.unitPrice || 0) === 0 ? String(it.hpp_average || "0") : r.unitPrice,
                                  }
                                : r
                            )
                          )
                        }
                      />
                      <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5">
                        <div>
                          <label className="block text-[11px] text-slate-600 mb-0.5">Qty</label>
                          <input
                            type="number"
                            min={1}
                            value={row.quantity}
                            onChange={(e) =>
                              setPurchaseLines((prev) =>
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
                            required
                            type="number"
                            min={0}
                            value={row.unitPrice}
                            onChange={(e) =>
                              setPurchaseLines((prev) =>
                                prev.map((r) => (r.id === row.id ? { ...r, unitPrice: e.target.value } : r))
                              )
                            }
                            className="w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm"
                          />
                        </div>
                        <div className="col-span-2 sm:col-span-1 flex flex-col justify-end text-right">
                          <span className="text-[10px] text-slate-500">Subtotal Baris</span>
                          <span className="text-sm font-bold text-slate-900">{formatIDR(sub)}</span>
                        </div>
                      </div>
                      {pbType === "SPAREPART_INVENTORY" && row.itemId && purchaseCalc.shipping > 0 && (
                        <div className="rounded-lg bg-sky-50 border border-sky-200 px-2.5 py-1.5 text-[11px] text-sky-900 flex flex-wrap items-center justify-between gap-2">
                          <span>Alokasi Ongkir Proporsional: <strong>{formatIDR(shipAlloc)}</strong></span>
                          <span>Est. HPP/unit: <strong>{formatIDR(effHppUnit)}</strong></span>
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>

            {pbType === "SPAREPART_INVENTORY" && (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs text-slate-600 mb-1">Ongkir Total (dialokasikan proporsional ke HPP)</label>
                  <input type="number" min={0} value={pbShip} onChange={(e) => setPbShip(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
                </div>
              </div>
            )}

            <div className="rounded-xl bg-slate-50 border border-slate-200 p-4 space-y-1.5 text-xs">
              <div className="flex justify-between">
                <span className="text-slate-600">Subtotal Barang ({purchaseLines.filter((r) => r.itemId).length} item terpilih)</span>
                <span className="font-semibold text-slate-900">{formatIDR(purchaseCalc.subtotal)}</span>
              </div>
              {pbType === "SPAREPART_INVENTORY" && (
                <div className="flex justify-between">
                  <span className="text-slate-600">Ongkir (Kapitalisasi ke HPP)</span>
                  <span className="font-semibold text-slate-900">{formatIDR(purchaseCalc.shipping)}</span>
                </div>
              )}
              <div className="flex justify-between pt-2 border-t-2 border-slate-300 text-sm font-bold text-brand-900">
                <span>Total Faktur Pembelian</span>
                <span>{formatIDR(purchaseCalc.total)}</span>
              </div>
            </div>

            <label className="flex items-center gap-2 text-xs text-slate-700">
              <input type="checkbox" checked={pbIsCredit} onChange={(e) => setPbIsCredit(e.target.checked)} />
              Beli Tempo / Kredit (Hutang Usaha)
            </label>
            {!pbIsCredit && (
              <select required value={pbAccountId} onChange={(e) => setPbAccountId(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm">
                {cashAccounts.map((a) => <option key={a.id} value={a.id}>Bayar dari {a.code} — {a.name}</option>)}
              </select>
            )}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              <div>
                <label className="block text-xs text-slate-600 mb-1">Garansi Pemasok</label>
                <select value={pbWarrantyLabel} onChange={(e) => setPbWarrantyLabel(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm">
                  <option value="Tanpa Garansi">Tanpa Garansi</option>
                  <option value="1 Minggu">1 Minggu</option>
                  <option value="1 Bulan">1 Bulan</option>
                  <option value="3 Bulan">3 Bulan</option>
                  <option value="1 Tahun">1 Tahun</option>
                </select>
              </div>
              <div>
                <label className="block text-xs text-slate-600 mb-1">Catatan (opsional)</label>
                <input value={pbNotes} onChange={(e) => setPbNotes(e.target.value)} placeholder="No. nota pemasok / keterangan..." className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
              </div>
            </div>

            <div className="flex flex-wrap justify-end gap-2 pt-3 border-t border-slate-200">
              <button type="button" onClick={() => navigate("/pembelian/daftar")} className="rounded-lg border border-slate-300 px-4 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50">
                Batal
              </button>
              <button type="submit" className="rounded-lg bg-brand-600 hover:bg-brand-700 text-white px-4 py-2 text-xs font-semibold">
                Simpan
              </button>
              <button type="button" onClick={() => void handleSavePurchase("close")} className="rounded-lg bg-slate-800 hover:bg-slate-900 text-white px-4 py-2 text-xs font-semibold">
                Simpan &amp; Tutup
              </button>
              <button type="button" onClick={() => void handleSavePurchase("new")} className="rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white px-4 py-2 text-xs font-semibold">
                Simpan &amp; Baru
              </button>
            </div>
          </form>

          <div className="bg-white rounded-xl border border-slate-200 p-5 space-y-3 h-fit">
            <h2 className="font-semibold text-sm">Jadwal Tagihan Rutin (H-3)</h2>
            {isManagerUp && (
              <form onSubmit={handleAddSchedule} className="space-y-2 pb-3 border-b border-slate-100">
                <input required value={schName} onChange={(e) => setSchName(e.target.value)} placeholder="Nama tagihan..." className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-xs" />
                <div className="grid grid-cols-2 gap-2">
                  <input type="number" min={1} max={28} value={schDay} onChange={(e) => setSchDay(Number(e.target.value))} placeholder="Tgl (1-28)" className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs" />
                  <input type="number" min={0} value={schAmt} onChange={(e) => setSchAmt(e.target.value)} placeholder="Estimasi Rp" className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs" />
                </div>
                <select required value={schItemId} onChange={(e) => setSchItemId(e.target.value)} className="w-full rounded-lg border border-slate-300 px-2 py-1.5 text-xs">
                  <option value="">Item...</option>
                  {opItems.map((i) => <option key={i.id} value={i.id}>{i.standardized_name}</option>)}
                </select>
                <select required value={schExpAcctId} onChange={(e) => setSchExpAcctId(e.target.value)} className="w-full rounded-lg border border-slate-300 px-2 py-1.5 text-xs">
                  <option value="">Akun Beban...</option>
                  {expenseAccounts.map((a) => <option key={a.id} value={a.id}>{a.code} {a.name}</option>)}
                </select>
                <button type="submit" className="w-full rounded-lg bg-slate-800 text-white py-1.5 text-xs font-semibold">Tambah Jadwal</button>
              </form>
            )}
            <div className="divide-y divide-slate-100 text-xs">
              {schedules.map((s) => (
                <div key={s.id} className="py-1.5 flex justify-between">
                  <span>{s.name} (tgl {s.due_day_of_month})</span>
                  <span className="font-semibold">{formatIDR(s.estimated_amount)}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {view === "po" && (
        <div className="space-y-4">
          <div className="bg-white rounded-xl border border-slate-200 p-4 space-y-2">
            <h2 className="font-semibold text-sm">Antrean Persetujuan Permintaan Part</h2>
            {pendingApprovals.length === 0 ? (
              <p className="text-xs text-slate-400">Tidak ada permintaan menunggu persetujuan.</p>
            ) : (
              <div className="divide-y divide-slate-100">
                {pendingApprovals.map((req) => (
                  <div key={req.id} className="py-3 flex flex-wrap items-center justify-between gap-2 text-xs">
                    <div>
                      <p className="font-bold">{req.standardized_part_name} × {req.quantity}</p>
                      <p className="text-slate-500">{req.status} • {formatDateTime(req.created_at)}</p>
                    </div>
                    {isSpvUp && (
                      <div className="flex gap-2">
                        <button type="button" onClick={() => void handleApprovePr(req)} className="rounded-lg bg-emerald-600 text-white px-3 py-1.5 font-semibold flex items-center gap-1">
                          <Check className="h-3.5 w-3.5" /> Setujui (PO)
                        </button>
                        <button
                          type="button"
                          onClick={async () => {
                            const reason = window.prompt("Alasan penolakan:");
                            if (!reason || reason.trim().length < 3) return;
                            await ticketsApi.rejectPartRequest(req.id, reason.trim());
                            await loadAll();
                          }}
                          className="rounded-lg bg-rose-600 text-white px-3 py-1.5 font-semibold flex items-center gap-1"
                        >
                          <X className="h-3.5 w-3.5" /> Tolak
                        </button>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>

          {lastApprovedQr && lastApprovedQr.codes.length > 0 && (
            <div className="bg-emerald-50 rounded-xl border border-emerald-200 p-4 space-y-2 text-xs">
              <div className="flex items-center justify-between gap-2">
                <p className="font-bold text-emerald-900">
                  Stiker QR Barang Siap Cetak — {lastApprovedQr.poNumber} ({lastApprovedQr.partName})
                </p>
                <button
                  type="button"
                  onClick={() => setLastApprovedQr(null)}
                  className="text-emerald-700 hover:underline"
                >
                  Tutup
                </button>
              </div>
              <div className="flex flex-wrap gap-2">
                {lastApprovedQr.codes.map((code) => (
                  <button
                    key={code}
                    type="button"
                    onClick={() =>
                      setPrintPayload({
                        kind: "qr-label",
                        title: lastApprovedQr.partName,
                        subtitle: lastApprovedQr.poNumber,
                        codeText: code,
                        qrPath: qrApi.partPath(code),
                        size: "30x20",
                      })
                    }
                    className="rounded-lg bg-white border border-emerald-300 hover:bg-emerald-100 text-emerald-900 px-3 py-1.5 font-mono font-semibold flex items-center gap-1.5"
                  >
                    <QrCode className="h-3.5 w-3.5" /> Cetak {code}
                  </button>
                ))}
              </div>
            </div>
          )}

          <div className="bg-white rounded-xl border border-slate-200 p-4 divide-y divide-slate-100 text-xs">
            <h2 className="font-semibold text-sm pb-2">Daftar Pesanan Pembelian ({orders.length})</h2>
            {orders.map((po) => (
              <div key={po.id} className="py-2.5 flex flex-wrap items-center justify-between gap-2">
                <div>
                  <p className="font-mono font-bold">{po.po_number}</p>
                  <p className="text-slate-500">{po.notes}</p>
                </div>
                <div className="flex items-center gap-2">
                  {po.status !== "RECEIVED" && po.status !== "CANCELLED" && (
                    <button
                      type="button"
                      onClick={() => navigate(`/pembelian/baru?po=${po.id}`)}
                      className="rounded-lg bg-brand-600 hover:bg-brand-700 text-white px-2.5 py-1 text-[11px] font-semibold flex items-center gap-1"
                    >
                      <PackageCheck className="h-3.5 w-3.5" /> Terima Barang → Faktur Beli
                    </button>
                  )}
                  <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-[10px] font-semibold h-fit">{po.status}</span>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {view === "retur" && (
        <div className="bg-white rounded-xl border border-slate-200 p-4 overflow-x-auto">
          <h2 className="font-semibold text-sm flex items-center gap-1.5 mb-3">
            <ShieldAlert className="h-4 w-4 text-rose-600" />
            Retur Pembelian &amp; Klaim Garansi Pemasok
          </h2>
          <table className="w-full text-xs">
            <thead>
              <tr className="text-left text-slate-500 border-b">
                <th className="py-2 pr-2">No. Faktur</th>
                <th className="py-2 pr-2">Tipe</th>
                <th className="py-2 pr-2">Total</th>
                <th className="py-2 pr-2">Status</th>
                <th className="py-2">Aksi</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {invoices.map((inv) => (
                <tr key={inv.id}>
                  <td className="py-2 pr-2 font-mono font-semibold">{inv.invoice_number}</td>
                  <td className="py-2 pr-2">{inv.invoice_type}</td>
                  <td className="py-2 pr-2">{formatIDR(inv.total_amount)}</td>
                  <td className="py-2 pr-2">{inv.status}</td>
                  <td className="py-2">
                    {isSpvUp && inv.status !== "VOIDED" && (
                      <button type="button" onClick={() => void handleVoidPurchase(inv)} className="rounded border border-rose-300 text-rose-700 px-2.5 py-1 hover:bg-rose-50 font-semibold">
                        Retur
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <PrintModal payload={printPayload} onClose={() => setPrintPayload(null)} />
    </AppShell>
  );
}
