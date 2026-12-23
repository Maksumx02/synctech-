import { useCallback, useEffect, useState, type FormEvent } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { Clock, MessageCircle, PackageCheck, Printer, QrCode, X } from "lucide-react";
import { AppShell } from "../components/AppShell";
import { AutoCodeQrField } from "../components/AutoCodeQrField";
import { ContactPicker } from "../components/ContactPicker";
import { DevicePicker } from "../components/DevicePicker";
import { ListToolbar } from "../components/ListToolbar";
import { PrintModal, type PrintPayload } from "../components/PrintModal";
import { extractApiError } from "../services/apiClient";
import { accountingApi, masterApi, qrApi, ticketsApi, transactionsApi } from "../services/endpoints";
import { useAuthStore } from "../stores/authStore";
import { useInvoiceTemplateStore } from "../stores/invoiceTemplateStore";
import type {
  Brand,
  ChartOfAccount,
  Contact,
  CustomerDevice,
  DeviceType,
  PartRequest,
  PaymentMethod,
  TicketFull,
  TicketStatusHistoryItem,
} from "../types/api";
import { downloadCsv } from "../utils/exportCsv";
import { exportDocumentPdf, exportTablePdf } from "../utils/exportPdf";
import {
  formatDurationLabel,
  normalizeDuration,
  type DurationUnit,
} from "../utils/duration";
import { ADMIN_ORDER_STATUS_META, formatDateTime, formatIDR } from "../utils/format";

const COMMON_ACCESSORIES: string[] = [
  "Charger / Adaptor",
  "Tas / Sleeve",
  "AC Cord / Kabel Power",
  "Kabel Data / USB",
  "Kabel HDMI / VGA",
  "Mouse",
  "Baterai",
  "Cartridge / Tinta",
  "Remote",
];

function inferPaymentMethod(acct?: ChartOfAccount): PaymentMethod {
  if (!acct) return "CASH";
  const name = acct.name.toLowerCase();
  if (name.includes("qris") || name.includes("dana") || name.includes("wallet")) return "QRIS";
  if (name.includes("bank") || name.includes("rekening") || name.includes("transfer")) return "BANK_TRANSFER";
  return "CASH";
}

export function TandaTerimaPage({ mode }: { mode: "active" | "history" | "new" }) {
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const tpl = useInvoiceTemplateStore();
  const user = useAuthStore((s) => s.user);
  const [msg, setMsg] = useState<{ kind: "ok" | "err"; text: string; savedTicket?: TicketFull } | null>(null);
  const [printPayload, setPrintPayload] = useState<PrintPayload | null>(null);
  const [search, setSearch] = useState("");
  const [selectedTicketId, setSelectedTicketId] = useState<string | null>(null);
  const [selectedHistory, setSelectedHistory] = useState<TicketStatusHistoryItem[]>([]);
  const [historyLoading, setHistoryLoading] = useState(false);

  const [tickets, setTickets] = useState<TicketFull[]>([]);
  const [contacts, setContacts] = useState<Contact[]>([]);
  const [devices, setDevices] = useState<CustomerDevice[]>([]);
  const [deviceTypes, setDeviceTypes] = useState<DeviceType[]>([]);
  const [brands, setBrands] = useState<Brand[]>([]);
  const [partRequests, setPartRequests] = useState<PartRequest[]>([]);
  const [cashAccounts, setCashAccounts] = useState<ChartOfAccount[]>([]);

  // Form Tanda Terima Barang (Servis)
  const [ticketNumber, setTicketNumber] = useState("");
  const [newDeviceCode, setNewDeviceCode] = useState("");
  const [customerId, setCustomerId] = useState("");
  const [unitLeftAtShop, setUnitLeftAtShop] = useState(true);
  const [isNewDeviceMode, setIsNewDeviceMode] = useState(false);
  const [selectedDevice, setSelectedDevice] = useState<CustomerDevice | null>(null);

  const [deviceTypeId, setDeviceTypeId] = useState("");
  const [brandId, setBrandId] = useState("");
  const [deviceModel, setDeviceModel] = useState("");
  const [serialNumber, setSerialNumber] = useState("");
  const [assetLabel, setAssetLabel] = useState("");
  const [checkedAcc, setCheckedAcc] = useState<string[]>([]);
  const [extraAcc, setExtraAcc] = useState("");
  const [complaint, setComplaint] = useState("");
  const [initialCheck, setInitialCheck] = useState("");
  const [estDurValue, setEstDurValue] = useState("3");
  const [estDurUnit, setEstDurUnit] = useState<DurationUnit>("Hari");
  const [estimateMode, setEstimateMode] = useState<"global" | "detail">("global");
  const [estGlobalFee, setEstGlobalFee] = useState("0");
  const [estServiceFee, setEstServiceFee] = useState("0");
  const [estPartName, setEstPartName] = useState("");
  const [estPartCost, setEstPartCost] = useState("0");

  // Opsi Uang Muka (DP) — opsional jika unit ditinggal, WAJIB jika unit tidak ditinggal (indent part)
  const [takeDp, setTakeDp] = useState(false);
  const [dpAmount, setDpAmount] = useState("0");
  const [dpAccountId, setDpAccountId] = useState("");

  const loadAll = useCallback(async () => {
    try {
      const [tk, c, dev, dts, b, pr, cb] = await Promise.all([
        ticketsApi.list(),
        masterApi.listContacts("customer"),
        masterApi.listDevices(),
        masterApi.listDeviceTypes(),
        masterApi.listBrands(),
        ticketsApi.listAllPartRequests("REQUESTED"),
        accountingApi.listCashBankAccounts(),
      ]);
      setTickets(tk as TicketFull[]);
      setContacts(c);
      setDevices(dev);
      setDeviceTypes(dts);
      setBrands(b);
      setPartRequests(pr);
      setCashAccounts(cb);
      if (cb.length > 0) setDpAccountId((prev) => prev || cb[0].id);
      if (dts.length > 0) {
        setDeviceTypeId((prev) => {
          if (prev) return prev;
          const laptop = dts.find((d) => d.name.toLowerCase() === "laptop");
          return (laptop ?? dts[0]).id;
        });
      }
    } catch (err) {
      setMsg({ kind: "err", text: extractApiError(err) });
    }
  }, []);

  const fetchNextCodes = useCallback(async () => {
    try {
      const [tRes, dRes] = await Promise.all([
        qrApi.nextCode("ticket"),
        qrApi.nextCode("device"),
      ]);
      setTicketNumber(tRes.code);
      setNewDeviceCode(dRes.code);
    } catch {
      // ignore preview error
    }
  }, []);

  useEffect(() => {
    void loadAll();
    if (mode === "new") void fetchNextCodes();
  }, [loadAll, mode, fetchNextCodes]);

  useEffect(() => {
    const tkParam = searchParams.get("ticket");
    if (tkParam && mode !== "new") {
      setSelectedTicketId(tkParam);
    }
  }, [searchParams, mode]);

  useEffect(() => {
    if (!selectedTicketId || mode === "new") {
      setSelectedHistory([]);
      return;
    }
    let active = true;
    setHistoryLoading(true);
    ticketsApi
      .getHistory(selectedTicketId)
      .then((rows) => {
        if (active) setSelectedHistory(rows);
      })
      .catch(() => {
        if (active) setSelectedHistory([]);
      })
      .finally(() => {
        if (active) setHistoryLoading(false);
      });
    return () => {
      active = false;
    };
  }, [selectedTicketId, mode]);

  const toggleAccessory = (item: string) => {
    setCheckedAcc((prev) =>
      prev.includes(item) ? prev.filter((x) => x !== item) : [...prev, item]
    );
  };

  const resetForm = () => {
    setSelectedDevice(null);
    setIsNewDeviceMode(false);
    setUnitLeftAtShop(true);
    setBrandId("");
    setDeviceModel("");
    setSerialNumber("");
    setAssetLabel("");
    setCheckedAcc([]);
    setExtraAcc("");
    setComplaint("");
    setInitialCheck("");
    setEstDurValue("3");
    setEstDurUnit("Hari");
    setEstimateMode("global");
    setEstGlobalFee("0");
    setEstServiceFee("0");
    setEstPartName("");
    setEstPartCost("0");
    setTakeDp(false);
    setDpAmount("0");
    void fetchNextCodes();
  };

  const handleSelectExistingDevice = (dev: CustomerDevice) => {
    setSelectedDevice(dev);
    setIsNewDeviceMode(false);
    setCustomerId(dev.customer_id);
    setBrandId(dev.brand_id);
    if (dev.device_type_id) setDeviceTypeId(dev.device_type_id);
    setDeviceModel(dev.device_model);
    setSerialNumber(dev.serial_number ?? "");
    setAssetLabel(dev.asset_label ?? "");
  };

  const handleSwitchNewDevice = () => {
    setSelectedDevice(null);
    setIsNewDeviceMode(true);
    setBrandId("");
    setDeviceModel("");
    setSerialNumber("");
    setAssetLabel("");
    if (!newDeviceCode) {
      void qrApi.nextCode("device").then((r) => setNewDeviceCode(r.code));
    }
  };

  const printDeviceSticker = (code: string, title: string, subtitle: string) => {
    setPrintPayload({
      kind: "qr-label",
      title,
      subtitle,
      codeText: code,
      qrPath: qrApi.renderPath(code),
      size: "30x20",
    });
  };

  const submitForm = async (afterAction: "stay" | "close" | "new") => {
    setMsg(null);
    if (!customerId) {
      setMsg({ kind: "err", text: "Pilih atau tambahkan pelanggan terlebih dahulu." });
      return;
    }
    if (!selectedDevice && (!brandId || !deviceModel.trim())) {
      setMsg({ kind: "err", text: "Pilih unit terdaftar (scan stiker QR) atau lengkapi Merk & Model untuk Unit Baru." });
      return;
    }

    const effectiveTakeDp = !unitLeftAtShop || takeDp;
    if (!unitLeftAtShop) {
      if (!estPartName.trim()) {
        setMsg({ kind: "err", text: "Mode Indent Part (Unit Tidak Ditinggal) wajib mengisi Nama Part yang akan diorder." });
        return;
      }
      if (Number(dpAmount) <= 0) {
        setMsg({ kind: "err", text: "Mode Indent Part (Unit Tidak Ditinggal) WAJIB menerima Uang Muka (DP) > Rp 0." });
        return;
      }
    } else if (takeDp && Number(dpAmount) <= 0) {
      setMsg({ kind: "err", text: "Nominal Uang Muka (DP) harus lebih besar dari Rp 0." });
      return;
    }

    const accList = [...checkedAcc];
    if (extraAcc.trim()) accList.push(extraAcc.trim());
    const combinedAcc = unitLeftAtShop ? accList.join(", ") : "";

    const isDetailMode = !unitLeftAtShop || estimateMode === "detail";
    const trimmedPart = isDetailMode ? estPartName.trim() : "";
    const finalServiceFee = isDetailMode ? (estServiceFee || "0") : (estGlobalFee || "0");
    const finalPartCost = isDetailMode ? (estPartCost || "0") : "0";
    const formattedDuration = formatDurationLabel(Number(estDurValue || 0), estDurUnit);

    const combinedNotes = [
      initialCheck.trim(),
      trimmedPart
        ? `[${unitLeftAtShop ? "Est. Order Part Awal" : "INDENT PART (Unit Belum di Toko)"}: ${trimmedPart}${Number(finalPartCost) > 0 ? ` (~${formatIDR(finalPartCost)})` : ""}]`
        : "",
    ]
      .filter(Boolean)
      .join(" | ");

    try {
      const created = await ticketsApi.create({
        ticket_number: ticketNumber.trim() || null,
        customer_id: customerId,
        device_id: selectedDevice ? selectedDevice.id : null,
        device_code: !selectedDevice && newDeviceCode.trim() ? newDeviceCode.trim() : null,
        device_type_id: selectedDevice ? selectedDevice.device_type_id : (deviceTypeId || null),
        asset_label: !selectedDevice && assetLabel.trim() ? assetLabel.trim() : null,
        unit_left_at_shop: unitLeftAtShop,
        indent_part_name: !unitLeftAtShop ? trimmedPart : null,
        brand_id: selectedDevice ? selectedDevice.brand_id : brandId,
        device_model: selectedDevice ? selectedDevice.device_model : deviceModel,
        serial_number: serialNumber || undefined,
        accessories_included: combinedAcc || undefined,
        initial_complaint: complaint,
        physical_condition_notes: combinedNotes || undefined,
        estimated_duration: formattedDuration || undefined,
        estimated_service_fee: finalServiceFee,
        estimated_part_cost: finalPartCost,
      });

      let dpNoteText = "";
      if (effectiveTakeDp && Number(dpAmount) > 0) {
        const acct = cashAccounts.find((a) => a.id === dpAccountId);
        const dp = await transactionsApi.createDownPayment({
          ticket_id: created.id,
          amount: dpAmount,
          payment_method: inferPaymentMethod(acct),
          account_id: dpAccountId || null,
        });
        dpNoteText = ` & Nota DP ${dp.dp_number} (${formatIDR(dp.amount)})`;
      }

      await loadAll();
      window.dispatchEvent(new Event("synchtech:reminders-refresh"));
      if (afterAction === "close") {
        navigate("/servis/tanda-terima");
        return;
      }
      if (afterAction === "new") {
        resetForm();
      } else {
        void fetchNextCodes();
      }
      setMsg({
        kind: "ok",
        text: unitLeftAtShop
          ? `Tanda Terima ${created.ticket_number} (Unit ${created.device_code ?? "-"})${dpNoteText} tersimpan & otomatis masuk antrean teknisi.`
          : `Order Indent Part ${created.ticket_number}${dpNoteText} tersimpan & otomatis masuk antrean PO (Pembelian > Pesanan Pembelian).`,
        savedTicket: created,
      });
    } catch (err) {
      setMsg({ kind: "err", text: extractApiError(err) });
    }
  };

  const isHistory = mode === "history";
  const scopedTickets = tickets.filter((t) =>
    isHistory
      ? t.status === "LUNAS" || t.status === "BATAL"
      : t.status !== "LUNAS" && t.status !== "BATAL"
  );

  const q = search.trim().toLowerCase();
  const filtered = scopedTickets.filter((t) => {
    if (!q) return true;
    const cust = contacts.find((c) => c.customer_id === t.customer_id);
    return (
      t.ticket_number.toLowerCase().includes(q) ||
      (t.device_code ?? "").toLowerCase().includes(q) ||
      (t.device_type_name ?? "").toLowerCase().includes(q) ||
      (t.asset_label ?? "").toLowerCase().includes(q) ||
      t.device_model.toLowerCase().includes(q) ||
      (cust?.full_name ?? "").toLowerCase().includes(q)
    );
  });

  const handleExport = () => {
    downloadCsv(
      isHistory ? "history-barang-servis.csv" : "tanda-terima-aktif.csv",
      ["No. Tanda Terima", "ID Unit", "Jenis", "Label Aset", "Tanggal", "Pelanggan", "Model", "Mode", "Keluhan", "Status"],
      filtered.map((t) => {
        const cust = contacts.find((c) => c.customer_id === t.customer_id);
        return [
          t.ticket_number,
          t.device_code ?? "",
          t.device_type_name ?? "",
          t.asset_label ?? "",
          formatDateTime(t.created_at),
          cust?.full_name ?? "-",
          t.device_model,
          t.unit_left_at_shop ? "Unit di Toko" : "Indent Part",
          t.initial_complaint,
          ADMIN_ORDER_STATUS_META[t.status].label,
        ];
      })
    );
  };

  const handleExportPdf = () => {
    exportTablePdf({
      filename: isHistory ? "history-barang-servis.pdf" : "tanda-terima-aktif.pdf",
      title: isHistory ? "History Barang Servis" : "Daftar Tanda Terima Barang (Aktif)",
      headers: ["No. Dokumen", "ID Unit", "Pelanggan", "Perangkat", "Est. Biaya", "Status"],
      rows: filtered.map((t) => [
        t.ticket_number,
        t.device_code ?? "-",
        contacts.find((c) => c.customer_id === t.customer_id)?.full_name ?? "-",
        `${t.device_type_name ? `[${t.device_type_name}] ` : ""}${t.device_model}`,
        formatIDR(Number(t.estimated_service_fee) + Number(t.estimated_part_cost)),
        ADMIN_ORDER_STATUS_META[t.status].label,
      ]),
      companyName: tpl.companyName,
      companyAddress: tpl.companyAddress,
    });
  };

  if (mode === "new") {
    return (
      <AppShell
        title="Tanda Terima Barang (Servis) Baru"
        subtitle="Unit ditinggal di toko atau order part indent (wajib DP)"
      >
        {msg && (
          <div className={`mb-4 rounded-lg px-4 py-2.5 text-sm border flex flex-wrap items-center justify-between gap-2 ${msg.kind === "ok" ? "bg-emerald-50 border-emerald-200 text-emerald-800" : "bg-rose-50 border-rose-200 text-rose-700"}`}>
            <span>{msg.text}</span>
            {msg.savedTicket && (
              <div className="flex flex-wrap gap-1.5">
                <button
                  type="button"
                  onClick={() => {
                    const t = msg.savedTicket!;
                    const br = brands.find((b) => b.id === t.brand_id);
                    const cust = contacts.find((c) => c.customer_id === t.customer_id);
                    void exportDocumentPdf(
                      { kind: "tanda-terima", ticket: t, customerName: cust?.full_name ?? "Pelanggan", brandName: br?.name ?? "" },
                      tpl,
                      user?.full_name ?? "Admin"
                    );
                  }}
                  className="rounded-lg bg-slate-800 hover:bg-slate-900 text-white px-3 py-1 text-xs font-semibold"
                >
                  Export PDF
                </button>
                <button
                  type="button"
                  onClick={() => {
                    const t = msg.savedTicket!;
                    const br = brands.find((b) => b.id === t.brand_id);
                    printDeviceSticker(
                      t.device_code || t.unit_qr_code,
                      `${br?.name ?? ""} ${t.device_model}`.trim(),
                      t.asset_label || t.serial_number || t.ticket_number
                    );
                  }}
                  className="rounded-lg bg-emerald-700 hover:bg-emerald-800 text-white px-3 py-1 text-xs font-semibold inline-flex items-center gap-1"
                >
                  <QrCode className="h-3.5 w-3.5" /> Stiker QR Unit
                </button>
              </div>
            )}
          </div>
        )}

        <form
          onSubmit={(e: FormEvent) => {
            e.preventDefault();
            void submitForm("stay");
          }}
          className="bg-white rounded-xl border border-slate-200 p-6 max-w-3xl space-y-4"
        >
          {/* Mode Penerimaan */}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
            <button
              type="button"
              onClick={() => setUnitLeftAtShop(true)}
              className={`rounded-xl border p-3 text-left transition ${
                unitLeftAtShop
                  ? "bg-brand-600 text-white border-brand-600"
                  : "bg-white text-slate-700 border-slate-300 hover:bg-slate-50"
              }`}
            >
              <p className="text-xs font-bold">Unit Ditinggal di Toko</p>
              <p className={`text-[10px] ${unitLeftAtShop ? "text-blue-100" : "text-slate-500"}`}>
                Masuk antrean teknisi • DP opsional
              </p>
            </button>
            <button
              type="button"
              onClick={() => {
                setUnitLeftAtShop(false);
                setEstimateMode("detail");
                setTakeDp(true);
              }}
              className={`rounded-xl border p-3 text-left transition ${
                !unitLeftAtShop
                  ? "bg-amber-600 text-white border-amber-600"
                  : "bg-white text-slate-700 border-slate-300 hover:bg-slate-50"
              }`}
            >
              <p className="text-xs font-bold">Unit Tidak Ditinggal (Indent Part)</p>
              <p className={`text-[10px] ${!unitLeftAtShop ? "text-amber-100" : "text-slate-500"}`}>
                Wajib DP • otomatis masuk antrean PO
              </p>
            </button>
          </div>

          <AutoCodeQrField
            label="No. Tanda Terima (Otomatis)"
            value={ticketNumber}
            editable={false}
            helper="Nomor terkunci otomatis & terhubung ke lembar kerja teknisi"
          />

          <ContactPicker
            role="customer"
            label="Pelanggan"
            required
            contacts={contacts}
            value={customerId}
            onChange={(c) => {
              const nextId = c?.customer_id ?? "";
              setCustomerId(nextId);
              if (selectedDevice && selectedDevice.customer_id !== nextId) {
                setSelectedDevice(null);
              }
            }}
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

          <DevicePicker
            devices={devices}
            selectedCustomerId={customerId}
            selectedDevice={selectedDevice}
            isNewMode={isNewDeviceMode}
            onSelectExisting={handleSelectExistingDevice}
            onSwitchNew={handleSwitchNewDevice}
            onPrintSticker={(d) =>
              printDeviceSticker(
                d.device_code,
                `${d.brand_name} ${d.device_model}`,
                d.asset_label || d.serial_number || d.customer_name
              )
            }
          />

          {isNewDeviceMode && (
            <div className="rounded-xl border border-emerald-200 bg-emerald-50/40 p-4 space-y-3">
              <AutoCodeQrField
                label="ID Unit / Stiker QR Permanen (Otomatis)"
                value={newDeviceCode}
                editable={false}
                helper="Cetak & tempel stiker kecil di perangkat agar riwayat servis terbaca bertahun-tahun"
              />
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Jenis Perangkat *</label>
                  <select required value={deviceTypeId} onChange={(e) => setDeviceTypeId(e.target.value)} className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm">
                    <option value="">Pilih Jenis...</option>
                    {deviceTypes.map((dt) => (
                      <option key={dt.id} value={dt.id}>{dt.name}</option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Merk Perangkat *</label>
                  <select required value={brandId} onChange={(e) => setBrandId(e.target.value)} className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm">
                    <option value="">Pilih Merk...</option>
                    {brands.map((b) => (
                      <option key={b.id} value={b.id}>{b.name}</option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Seri / Model Perangkat *</label>
                  <input required value={deviceModel} onChange={(e) => setDeviceModel(e.target.value)} placeholder="mis. ThinkPad T14 / Canon G2010" className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm" />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Nomor Seri (SN)</label>
                  <input value={serialNumber} onChange={(e) => setSerialNumber(e.target.value)} placeholder="Opsional" className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-mono" />
                </div>
                <div className="md:col-span-2">
                  <label className="block text-xs font-medium text-slate-700 mb-1">Label Aset / Identitas Unit</label>
                  <input value={assetLabel} onChange={(e) => setAssetLabel(e.target.value)} placeholder="mis. Pabrik Line A #03 (membedakan unit kembar)" className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm" />
                </div>
              </div>
            </div>
          )}

          {/* Kelengkapan Masuk (Ceklis + Manual) hanya saat unit ditinggal */}
          {unitLeftAtShop && (
            <div className="rounded-xl border border-slate-200 p-4 space-y-2.5">
              <label className="block text-xs font-bold text-slate-800">Kelengkapan Masuk</label>
              <div className="grid grid-cols-2 sm:grid-cols-3 gap-2 text-xs">
                {COMMON_ACCESSORIES.map((acc) => (
                  <label key={acc} className="inline-flex items-center gap-2 text-slate-700 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={checkedAcc.includes(acc)}
                      onChange={() => toggleAccessory(acc)}
                    />
                    {acc}
                  </label>
                ))}
              </div>
              <input
                value={extraAcc}
                onChange={(e) => setExtraAcc(e.target.value)}
                placeholder="Kelengkapan lain (tulis manual, mis. Dongle, Dus, Flashdisk)..."
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
              />
            </div>
          )}

          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">Keluhan Awal Pelanggan *</label>
            <textarea required value={complaint} onChange={(e) => setComplaint(e.target.value)} rows={2} placeholder="Keluhan yang disampaikan pelanggan..." className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">Pengecekan Awal / Kondisi Masuk (oleh Admin/Kasir)</label>
            <textarea value={initialCheck} onChange={(e) => setInitialCheck(e.target.value)} rows={2} placeholder="mis. Keyboard beberapa tombol error, LCD pecah, bodi lecet ringan..." className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
          </div>

          {/* Estimasi Pengerjaan (auto-convert) + Estimasi Biaya (Global / Rinci) & DP */}
          <div className={`rounded-xl border p-4 space-y-3 ${!unitLeftAtShop ? "bg-amber-50 border-amber-300" : "bg-slate-50 border-slate-200"}`}>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="text-xs font-bold text-slate-800">
                {unitLeftAtShop
                  ? "Estimasi Pengerjaan & Biaya"
                  : "Detail Order Part Indent (Unit Tidak Ditinggal — Wajib DP)"}
              </p>
              {unitLeftAtShop && (
                <div className="inline-flex rounded-lg border border-slate-300 bg-white p-0.5 text-[11px] font-semibold">
                  <button
                    type="button"
                    onClick={() => setEstimateMode("global")}
                    className={`px-2.5 py-1 rounded-md transition ${estimateMode === "global" ? "bg-brand-600 text-white" : "text-slate-600 hover:bg-slate-100"}`}
                  >
                    Estimasi Global
                  </button>
                  <button
                    type="button"
                    onClick={() => setEstimateMode("detail")}
                    className={`px-2.5 py-1 rounded-md transition ${estimateMode === "detail" ? "bg-brand-600 text-white" : "text-slate-600 hover:bg-slate-100"}`}
                  >
                    Rinci (Jasa + Part)
                  </button>
                </div>
              )}
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              <div>
                <label className="block text-xs text-slate-600 mb-1">Estimasi Pengerjaan</label>
                <div className="flex gap-2">
                  <input
                    type="number"
                    min={0}
                    value={estDurValue}
                    onChange={(e) => {
                      const raw = e.target.value;
                      if (raw === "") {
                        setEstDurValue("");
                        return;
                      }
                      const num = Number(raw);
                      const norm = normalizeDuration(num, estDurUnit);
                      if (norm.unit !== estDurUnit && num > 0) {
                        setEstDurValue(String(norm.amount));
                        setEstDurUnit(norm.unit);
                      } else {
                        setEstDurValue(raw);
                      }
                    }}
                    placeholder="Angka"
                    className="w-24 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                  />
                  <select
                    value={estDurUnit}
                    onChange={(e) => {
                      const nextUnit = e.target.value as DurationUnit;
                      const norm = normalizeDuration(Number(estDurValue || 0), nextUnit);
                      setEstDurUnit(norm.unit);
                      if (norm.amount > 0) setEstDurValue(String(norm.amount));
                    }}
                    className="flex-1 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                  >
                    <option value="Hari">Hari</option>
                    <option value="Minggu">Minggu</option>
                    <option value="Bulan">Bulan</option>
                  </select>
                </div>
                <p className="text-[10px] text-slate-500 mt-0.5">
                  Otomatis konversi: 7 Hari → 1 Minggu, 30 Hari → 1 Bulan
                </p>
              </div>

              {unitLeftAtShop && estimateMode === "global" ? (
                <div>
                  <label className="block text-xs text-slate-600 mb-1">Estimasi Biaya Global (Rp)</label>
                  <input
                    type="number"
                    min={0}
                    value={estGlobalFee}
                    onChange={(e) => setEstGlobalFee(e.target.value)}
                    placeholder="0"
                    className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                  />
                  <p className="text-[10px] text-slate-500 mt-0.5">
                    Isi 0 jika belum bisa diestimasi / menunggu diagnosa teknisi
                  </p>
                </div>
              ) : (
                <div>
                  <label className="block text-xs text-slate-600 mb-1">Biaya Jasa / Pasang (Rp)</label>
                  <input
                    type="number"
                    min={0}
                    value={estServiceFee}
                    onChange={(e) => setEstServiceFee(e.target.value)}
                    className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                  />
                </div>
              )}

              {(!unitLeftAtShop || estimateMode === "detail") && (
                <>
                  <div>
                    <label className="block text-xs text-slate-600 mb-1">
                      Nama Part yang Diorder {!unitLeftAtShop ? "*" : "(opsional)"}
                    </label>
                    <input
                      required={!unitLeftAtShop}
                      value={estPartName}
                      onChange={(e) => setEstPartName(e.target.value)}
                      placeholder="mis. Keyboard Asus X441 / Printhead Canon G2010"
                      className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-xs text-slate-600 mb-1">Estimasi Harga Part (Rp)</label>
                    <input
                      type="number"
                      min={0}
                      value={estPartCost}
                      onChange={(e) => setEstPartCost(e.target.value)}
                      className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                    />
                  </div>
                </>
              )}
            </div>

            <div className="pt-2 border-t border-slate-200/80 space-y-2">
              <label className="inline-flex items-center gap-2 text-xs font-semibold text-slate-800 cursor-pointer">
                <input
                  type="checkbox"
                  checked={!unitLeftAtShop || takeDp}
                  disabled={!unitLeftAtShop}
                  onChange={(e) => {
                    setTakeDp(e.target.checked);
                    if (e.target.checked && Number(dpAmount) <= 0 && Number(estPartCost) > 0) {
                      setDpAmount(String(Math.round(Number(estPartCost) * 0.5)));
                    }
                  }}
                />
                {unitLeftAtShop
                  ? "Terima Uang Muka (DP) di Tempat (opsional)"
                  : "Wajib Terima Uang Muka (DP) Order Part Indent"}
              </label>
              {(!unitLeftAtShop || takeDp) && (
                <div className="grid grid-cols-1 md:grid-cols-2 gap-3 pt-1">
                  <div>
                    <label className="block text-xs text-slate-600 mb-1">Nominal DP (Rp) *</label>
                    <input
                      required
                      type="number"
                      min={1}
                      value={dpAmount}
                      onChange={(e) => setDpAmount(e.target.value)}
                      className="w-full rounded-lg border border-emerald-400 bg-white px-3 py-2 text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-xs text-slate-600 mb-1">Akun Penerimaan DP *</label>
                    <select
                      required
                      value={dpAccountId}
                      onChange={(e) => setDpAccountId(e.target.value)}
                      className="w-full rounded-lg border border-emerald-400 bg-white px-3 py-2 text-sm"
                    >
                      {cashAccounts.map((a) => (
                        <option key={a.id} value={a.id}>{a.code} — {a.name}</option>
                      ))}
                    </select>
                  </div>
                </div>
              )}
            </div>
          </div>

          <p className="text-[11px] text-slate-500">
            Total estimasi awal:{" "}
            <strong className="text-slate-900">
              {(() => {
                const totalEst =
                  !unitLeftAtShop || estimateMode === "detail"
                    ? Number(estServiceFee || 0) + Number(estPartCost || 0)
                    : Number(estGlobalFee || 0);
                return totalEst > 0 ? formatIDR(totalEst) : "Menunggu diagnosa teknisi";
              })()}
            </strong>
            {formatDurationLabel(Number(estDurValue || 0), estDurUnit) && (
              <> • Durasi: <strong>{formatDurationLabel(Number(estDurValue || 0), estDurUnit)}</strong></>
            )}
            {(!unitLeftAtShop || takeDp) && Number(dpAmount) > 0 && (
              <>
                {" "}• DP diterima: <strong className="text-emerald-700">{formatIDR(dpAmount)}</strong>
              </>
            )}
          </p>

          <div className="flex flex-wrap justify-end gap-2 pt-3 border-t border-slate-200">
            <button
              type="button"
              onClick={() => navigate("/servis/tanda-terima")}
              className="rounded-lg border border-slate-300 px-4 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              Batal
            </button>
            <button
              type="submit"
              className="rounded-lg bg-brand-600 hover:bg-brand-700 text-white px-4 py-2 text-xs font-semibold"
            >
              Simpan
            </button>
            <button
              type="button"
              onClick={() => void submitForm("close")}
              className="rounded-lg bg-slate-800 hover:bg-slate-900 text-white px-4 py-2 text-xs font-semibold"
            >
              Simpan &amp; Tutup
            </button>
            <button
              type="button"
              onClick={() => void submitForm("new")}
              className="rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white px-4 py-2 text-xs font-semibold"
            >
              Simpan &amp; Baru
            </button>
          </div>
        </form>

        <PrintModal payload={printPayload} onClose={() => setPrintPayload(null)} />
      </AppShell>
    );
  }

  return (
    <AppShell
      title={isHistory ? "History Barang Servis" : "Tanda Terima Barang (Aktif)"}
      subtitle={
        isHistory
          ? "Arsip unit servis yang sudah selesai (Lunas) atau dibatalkan"
          : "Daftar servis aktif & order indent part beserta tombol Unit Tiba"
      }
    >
      {msg && (
        <div className={`mb-4 rounded-lg px-4 py-2.5 text-sm border ${msg.kind === "ok" ? "bg-emerald-50 border-emerald-200 text-emerald-800" : "bg-rose-50 border-rose-200 text-rose-700"}`}>
          {msg.text}
        </div>
      )}

      <ListToolbar
        newLabel={isHistory ? undefined : "Tanda Terima Baru"}
        onNew={isHistory ? undefined : () => navigate("/servis/baru")}
        onPrint={() => window.print()}
        onExport={handleExport}
        onExportPdf={handleExportPdf}
        onRefresh={() => void loadAll()}
        showDesignButton
        searchValue={search}
        onSearchChange={setSearch}
        searchPlaceholder="Cari / scan no. tanda terima, DEV-..., jenis..."
      />

      {!isHistory && partRequests.length > 0 && (
        <div className="mb-4 bg-amber-50 rounded-xl border border-amber-200 p-4 space-y-2">
          <h3 className="text-xs font-bold text-amber-900">Menunggu Konfirmasi Biaya Part dari Pelanggan</h3>
          {partRequests.map((r) => (
            <div key={r.id} className="bg-white rounded-lg p-3 flex items-center justify-between gap-2 text-xs">
              <div>
                <p className="font-semibold">{r.standardized_part_name} × {r.quantity}</p>
                <p className="text-slate-500">Est. Jual: {formatIDR(r.estimated_sell_price)}</p>
              </div>
              <button
                type="button"
                onClick={async () => {
                  await ticketsApi.confirmPartCustomer(r.id);
                  setMsg({ kind: "ok", text: "Konfirmasi pelanggan tersimpan; diteruskan ke persetujuan pembelian." });
                  await loadAll();
                }}
                className="rounded-lg bg-amber-600 hover:bg-amber-700 text-white px-3 py-1.5 font-semibold"
              >
                Konfirmasi OK
              </button>
            </div>
          ))}
        </div>
      )}

      <div className="print-target bg-white rounded-xl border border-slate-200 p-4 overflow-x-auto">
        <table className="w-full text-xs">
          <thead>
            <tr className="text-left text-slate-500 border-b">
              <th className="py-2 pr-2">No. Tanda Terima</th>
              <th className="py-2 pr-2">Pelanggan</th>
              <th className="py-2 pr-2">Unit &amp; ID Stiker</th>
              <th className="py-2 pr-2">Pengecekan Awal / Kelengkapan</th>
              <th className="py-2 pr-2">Est. Biaya</th>
              <th className="py-2 pr-2">Status</th>
              <th className="no-print py-2">Aksi</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {filtered.map((t) => {
              const cust = contacts.find((c) => c.customer_id === t.customer_id);
              const br = brands.find((b) => b.id === t.brand_id);
              const estTotal = Number(t.estimated_service_fee) + Number(t.estimated_part_cost);
              return (
                <tr
                  key={t.id}
                  onClick={() => setSelectedTicketId(t.id)}
                  className={`cursor-pointer transition ${
                    selectedTicketId === t.id ? "bg-brand-50/70" : "hover:bg-slate-50"
                  }`}
                >
                  <td className="py-2.5 pr-2 font-mono font-semibold whitespace-nowrap">{t.ticket_number}</td>
                  <td className="py-2.5 pr-2">{cust?.full_name ?? "-"}</td>
                  <td className="py-2.5 pr-2">
                    <p className="font-medium text-slate-800">
                      {t.device_type_name ? `[${t.device_type_name}] ` : ""}{br?.name} {t.device_model}
                    </p>
                    <p className="text-[10px] text-slate-500 font-mono">
                      {t.device_code ?? t.unit_qr_code}
                      {t.asset_label ? ` • ${t.asset_label}` : ""}
                    </p>
                  </td>
                  <td className="py-2.5 pr-2 max-w-[220px] text-slate-600">
                    <p className="truncate" title={t.physical_condition_notes ?? t.initial_complaint}>
                      {t.physical_condition_notes || t.initial_complaint}
                    </p>
                    {!t.unit_left_at_shop && (
                      <span className="inline-block mt-0.5 rounded-full bg-amber-100 text-amber-800 px-1.5 py-0.5 text-[9px] font-semibold">
                        Indent (Unit Belum di Toko)
                      </span>
                    )}
                  </td>
                  <td className="py-2.5 pr-2 whitespace-nowrap">{formatIDR(estTotal)}</td>
                  <td className="py-2.5 pr-2">
                    <span className={`rounded-full px-2 py-0.5 text-[10px] font-semibold whitespace-nowrap ${ADMIN_ORDER_STATUS_META[t.status].badgeClass}`}>
                      {ADMIN_ORDER_STATUS_META[t.status].label}
                    </span>
                  </td>
                  <td className="no-print py-2.5 flex flex-wrap gap-1" onClick={(e) => e.stopPropagation()}>
                    {!isHistory && !t.unit_left_at_shop && t.status !== "LUNAS" && t.status !== "BATAL" && (
                      <button
                        type="button"
                        onClick={async () => {
                          await ticketsApi.markUnitArrived(t.id);
                          setMsg({ kind: "ok", text: `Unit ${t.ticket_number} tiba di toko & masuk antrean kerja teknisi.` });
                          await loadAll();
                        }}
                        className="rounded bg-emerald-600 hover:bg-emerald-700 text-white px-2 py-1 font-semibold flex items-center gap-1"
                        title="Tandai unit pelanggan sudah dibawa ke toko"
                      >
                        <PackageCheck className="h-3 w-3" /> Unit Tiba
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={() =>
                        printDeviceSticker(
                          t.device_code || t.unit_qr_code,
                          `${br?.name ?? ""} ${t.device_model}`.trim(),
                          t.asset_label || t.serial_number || cust?.full_name || ""
                        )
                      }
                      className="rounded border border-brand-200 text-brand-700 px-2 py-1 hover:bg-brand-50 flex items-center gap-1"
                    >
                      <QrCode className="h-3 w-3" /> Stiker
                    </button>
                    <button
                      type="button"
                      onClick={() =>
                        setPrintPayload({
                          kind: "tanda-terima",
                          ticket: t,
                          customerName: cust?.full_name ?? "Pelanggan",
                          brandName: br?.name ?? "",
                        })
                      }
                      className="rounded border border-slate-200 px-2 py-1 hover:bg-slate-50 flex items-center gap-1"
                    >
                      <Printer className="h-3 w-3" /> Cetak/PDF
                    </button>
                    <button
                      type="button"
                      onClick={async () => {
                        const res = await ticketsApi.getWhatsappLink(t.id);
                        window.open(res.whatsapp_url, "_blank", "noopener,noreferrer");
                      }}
                      className="rounded border border-emerald-200 text-emerald-700 px-2 py-1 hover:bg-emerald-50 flex items-center gap-1"
                    >
                      <MessageCircle className="h-3 w-3" /> WA
                    </button>
                    {!isHistory && t.status !== "LUNAS" && t.status !== "BATAL" && (
                      <button
                        type="button"
                        onClick={async () => {
                          const reason = window.prompt("Alasan Pembatalan Tanda Terima:");
                          if (!reason || reason.trim().length < 3) return;
                          const res = await ticketsApi.cancel(t.id, reason.trim());
                          setMsg({
                            kind: "ok",
                            text: `Tanda Terima dibatalkan. ${res.unreserved_part_count} part kembali ke stok. DP aktif: ${formatIDR(res.active_dp_total)}.`,
                          });
                          await loadAll();
                          window.dispatchEvent(new Event("synchtech:reminders-refresh"));
                        }}
                        className="rounded border border-rose-200 text-rose-700 px-2 py-1 hover:bg-rose-50"
                      >
                        Batal
                      </button>
                    )}
                  </td>
                </tr>
              );
            })}
            {filtered.length === 0 && (
              <tr>
                <td colSpan={7} className="py-6 text-center text-slate-400">
                  {isHistory ? "Belum ada riwayat servis selesai / dibatalkan." : "Tidak ada tanda terima aktif saat ini."}
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      {/* Panel Master-Detail & Timeline Riwayat Status Kronologis */}
      {selectedTicketId && (() => {
        const sel = tickets.find((x) => x.id === selectedTicketId);
        if (!sel) return null;
        const selCust = contacts.find((c) => c.customer_id === sel.customer_id);
        const selBrand = brands.find((b) => b.id === sel.brand_id);
        const selEst = Number(sel.estimated_service_fee) + Number(sel.estimated_part_cost);
        return (
          <div className="no-print mt-4 bg-white rounded-xl border border-brand-200 shadow-sm p-5 space-y-4">
            <div className="flex flex-wrap items-start justify-between gap-2 border-b border-slate-100 pb-3">
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono text-sm font-bold text-slate-900">{sel.ticket_number}</span>
                  <span className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${ADMIN_ORDER_STATUS_META[sel.status].badgeClass}`}>
                    {ADMIN_ORDER_STATUS_META[sel.status].label}
                  </span>
                  {sel.is_under_warranty && (
                    <span className="rounded-full bg-emerald-100 text-emerald-800 px-2 py-0.5 text-[10px] font-semibold">
                      Garansi RMA
                    </span>
                  )}
                </div>
                <p className="text-xs text-slate-600 mt-0.5">
                  {selCust?.full_name ?? "-"} • {selBrand?.name} {sel.device_model}
                  {sel.device_code ? ` • ID Unit: ${sel.device_code}` : ""}
                </p>
              </div>
              <button
                type="button"
                onClick={() => {
                  setSelectedTicketId(null);
                  if (searchParams.get("ticket")) setSearchParams({});
                }}
                className="text-slate-400 hover:text-slate-700 p-1"
                aria-label="Tutup panel detail"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-2 gap-5 text-xs">
              <div className="space-y-2">
                <p className="font-bold text-slate-800">Rincian Unit &amp; Estimasi</p>
                <div className="rounded-lg bg-slate-50 border border-slate-100 p-3 space-y-1.5">
                  <p><span className="text-slate-500">Keluhan:</span> <strong>{sel.initial_complaint}</strong></p>
                  <p><span className="text-slate-500">Kelengkapan:</span> {sel.accessories_included || "-"}</p>
                  <p><span className="text-slate-500">Pengecekan Awal:</span> {sel.physical_condition_notes || "-"}</p>
                  <p>
                    <span className="text-slate-500">Estimasi Biaya:</span>{" "}
                    <strong>
                      {sel.is_under_warranty && sel.ticket_type === "GARANSI_RMA"
                        ? "Rp 0 (Gratis Garansi)"
                        : selEst > 0
                        ? formatIDR(selEst)
                        : "Belum ditentukan (menunggu diagnosa)"}
                    </strong>
                  </p>
                  <p>
                    <span className="text-slate-500">Tenggat Estimasi:</span>{" "}
                    {sel.estimated_due_at
                      ? `${formatDateTime(sel.estimated_due_at)} (${sel.estimated_duration ?? "-"})`
                      : sel.estimated_duration || "Belum ditentukan"}
                  </p>
                  {sel.diagnosis_damage && (
                    <p className="pt-1 border-t border-slate-200">
                      <span className="text-slate-500">Diagnosa Teknisi:</span>{" "}
                      {sel.diagnosis_damage} — {sel.diagnosis_action} ({sel.diagnosis_ic_location})
                    </p>
                  )}
                </div>
              </div>

              <div className="space-y-2">
                <p className="font-bold text-slate-800 flex items-center gap-1.5">
                  <Clock className="h-3.5 w-3.5 text-brand-600" />
                  Riwayat Status Kronologis
                </p>
                {historyLoading ? (
                  <p className="text-slate-400">Memuat riwayat status...</p>
                ) : selectedHistory.length === 0 ? (
                  <p className="text-slate-400">Belum ada catatan riwayat perubahan status untuk unit ini.</p>
                ) : (
                  <ol className="space-y-2 border-l-2 border-brand-200 pl-3 max-h-56 overflow-y-auto">
                    {selectedHistory.map((h) => (
                      <li key={h.id} className="space-y-0.5">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="font-semibold text-slate-900">
                            {h.to_status_label}
                            <span className="ml-1 text-[10px] font-normal text-slate-500">
                              oleh {h.changed_by_name}
                            </span>
                          </span>
                          <span className="text-[10px] text-slate-400 whitespace-nowrap">
                            {formatDateTime(h.changed_at)}
                          </span>
                        </div>
                        {h.notes && <p className="text-[11px] text-slate-600">{h.notes}</p>}
                      </li>
                    ))}
                  </ol>
                )}
              </div>
            </div>
          </div>
        );
      })()}

      <PrintModal payload={printPayload} onClose={() => setPrintPayload(null)} />
    </AppShell>
  );
}
