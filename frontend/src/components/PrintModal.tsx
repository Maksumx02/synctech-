import { useEffect, useState } from "react";
import { FileDown, Printer, X } from "lucide-react";
import { qrApi } from "../services/endpoints";
import { useAuthStore } from "../stores/authStore";
import { useInvoiceTemplateStore } from "../stores/invoiceTemplateStore";
import type { PurchaseInvoice, SalesInvoice, TicketFull } from "../types/api";
import { exportDocumentPdf } from "../utils/exportPdf";
import { formatWarrantyDays } from "../utils/duration";
import { formatDateTime, formatIDR } from "../utils/format";

export type PrintPayload =
  | {
      kind: "thermal-receipt";
      invoice: SalesInvoice;
      customerName: string;
      customerCode?: string;
      ticketNumber?: string;
    }
  | {
      kind: "tanda-terima";
      ticket: TicketFull;
      customerName: string;
      brandName: string;
    }
  | {
      kind: "purchase-invoice";
      invoice: PurchaseInvoice;
      supplierName: string;
    }
  | {
      kind: "qr-label";
      title: string;
      subtitle: string;
      codeText: string;
      qrPath: string;
      size: "40x30" | "30x20";
    };

function fmtNum(val: string | number): string {
  const num = Number(val ?? 0);
  if (!Number.isFinite(num)) return "0";
  return new Intl.NumberFormat("id-ID", { maximumFractionDigits: 0 }).format(num);
}

function fmtShortDate(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" });
}

function useQrBlob(path: string | null): string | null {
  const [url, setUrl] = useState<string | null>(null);
  useEffect(() => {
    if (!path) {
      setUrl(null);
      return;
    }
    let objectUrl: string | null = null;
    let cancelled = false;
    qrApi
      .fetchPngBlobUrl(path)
      .then((res) => {
        if (cancelled) {
          URL.revokeObjectURL(res);
          return;
        }
        objectUrl = res;
        setUrl(res);
      })
      .catch(() => {
        if (!cancelled) setUrl(null);
      });
    return () => {
      cancelled = true;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [path]);
  return url;
}

export function PrintModal({ payload, onClose }: { payload: PrintPayload | null; onClose: () => void }) {
  const tpl = useInvoiceTemplateStore();
  const user = useAuthStore((s) => s.user);
  const [exporting, setExporting] = useState(false);

  const primaryQrPath = payload
    ? payload.kind === "qr-label"
      ? payload.qrPath
      : payload.kind === "thermal-receipt" && tpl.showTrackingCode
      ? qrApi.invoiceWarrantyPath(payload.invoice.id)
      : payload.kind === "tanda-terima" && tpl.showTrackingCode
      ? qrApi.ticketPublicPath(payload.ticket.id)
      : payload.kind === "purchase-invoice" && tpl.showTrackingCode
      ? qrApi.renderPath(payload.invoice.invoice_number)
      : null
    : null;

  const paymentQrisPath =
    payload &&
    (payload.kind === "thermal-receipt" || payload.kind === "tanda-terima") &&
    tpl.showPaymentQris &&
    tpl.qrisPayload.trim()
      ? qrApi.renderPath(tpl.qrisPayload.trim())
      : null;

  const primaryQrUrl = useQrBlob(primaryQrPath);
  const paymentQrisUrl = useQrBlob(paymentQrisPath);

  if (!payload) return null;

  const isThermal = tpl.paperSize === "80mm";
  const cpLines = tpl.companyPhone
    .split("|")
    .map((s) => s.trim())
    .filter(Boolean);

  const handleExportPdf = async () => {
    setExporting(true);
    try {
      await exportDocumentPdf(payload, tpl, user?.full_name ?? "Admin");
    } finally {
      setExporting(false);
    }
  };

  const titleLabel =
    payload.kind === "thermal-receipt"
      ? `Sales Invoice (${tpl.paperSize})`
      : payload.kind === "tanda-terima"
      ? `Tanda Terima Barang (${tpl.paperSize})`
      : payload.kind === "purchase-invoice"
      ? `Purchase Invoice (${tpl.paperSize})`
      : `Label QR (${payload.size}mm)`;

  const paperClass =
    tpl.paperSize === "A4"
      ? "print-paper-a4 w-full max-w-3xl font-sans text-xs"
      : tpl.paperSize === "A5"
      ? "print-paper-a5 w-full max-w-3xl font-sans text-xs"
      : "print-thermal-80mm w-80 font-mono text-[11px]";

  return (
    <div className="fixed inset-0 z-50 bg-slate-900/60 flex items-center justify-center p-4 overflow-y-auto">
      <div className="bg-white rounded-xl shadow-xl max-w-4xl w-full overflow-hidden my-auto">
        <div className="no-print flex items-center justify-between px-4 py-3 border-b border-slate-200">
          <h3 className="font-semibold text-sm text-slate-900">{titleLabel}</h3>
          <button type="button" onClick={onClose} className="p-1 text-slate-500 hover:text-slate-800">
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="p-5 flex justify-center bg-slate-100 max-h-[75vh] overflow-y-auto">
          {payload.kind === "qr-label" ? (
            <div
              className={`print-target bg-white border border-slate-300 rounded p-3 flex flex-col items-center justify-center text-center ${
                payload.size === "40x30" ? "print-label-40x30 w-56" : "print-label-30x20 w-44"
              }`}
            >
              <p className="font-bold text-xs tracking-wide">{tpl.companyName}</p>
              <p className="text-[11px] font-medium truncate max-w-full">{payload.title}</p>
              {primaryQrUrl && <img src={primaryQrUrl} alt={payload.codeText} className="w-24 h-24 my-1 object-contain" />}
              <p className="text-[10px] font-mono break-all">{payload.codeText}</p>
              <p className="text-[10px] text-slate-600">{payload.subtitle}</p>
            </div>
          ) : !isThermal ? (
            /* ===== Accurate 5 Synctech Solution Invoice Layout (A5 Landscape / A4) ===== */
            <div className={`print-target bg-white border border-slate-300 p-6 space-y-4 ${paperClass}`}>
              {/* Top 2-Column Header */}
              <div className="flex flex-wrap justify-between items-start gap-4">
                <div className="flex items-start gap-3">
                  {tpl.companyLogoDataUrl ? (
                    <img src={tpl.companyLogoDataUrl} alt="Logo" className="h-16 w-16 object-contain shrink-0" />
                  ) : (
                    <div className="h-14 w-14 rounded-lg border-2 border-brand-900 flex flex-col items-center justify-center shrink-0 text-brand-900 leading-none">
                      <span className="font-extrabold text-base">ST</span>
                      <span className="text-[7px] font-bold tracking-wider">SOL</span>
                    </div>
                  )}
                  <div className="leading-snug">
                    <p className="text-base font-bold text-slate-900">{tpl.companyName}</p>
                    <p className="text-[11px] text-slate-700">{tpl.companyAddress}</p>
                    {cpLines.map((ln) => (
                      <p key={ln} className="text-[11px] text-slate-700">{ln}</p>
                    ))}
                    {tpl.companyNpwp && (
                      <p className="text-[10px] text-slate-500">NPWP: {tpl.companyNpwp}</p>
                    )}
                  </div>
                </div>

                <div className="text-right min-w-[220px]">
                  <p className="text-2xl font-extrabold text-slate-900 tracking-tight">
                    {payload.kind === "thermal-receipt"
                      ? "Sales Invoice"
                      : payload.kind === "tanda-terima"
                      ? "Tanda Terima Servis"
                      : "Purchase Invoice"}
                  </p>
                  <table className="ml-auto mt-2 text-[11px] text-left">
                    <tbody>
                      <tr>
                        <td className="pr-3 text-slate-600">Invoice No.</td>
                        <td className="pr-2">:</td>
                        <td className="font-mono font-semibold text-slate-900">
                          {payload.kind === "tanda-terima"
                            ? payload.ticket.ticket_number
                            : payload.invoice.invoice_number}
                        </td>
                      </tr>
                      <tr>
                        <td className="pr-3 text-slate-600">Invoice Date</td>
                        <td className="pr-2">:</td>
                        <td className="text-slate-900">
                          {payload.kind === "purchase-invoice"
                            ? payload.invoice.invoice_date
                            : payload.kind === "tanda-terima"
                            ? fmtShortDate(payload.ticket.created_at)
                            : fmtShortDate(payload.invoice.created_at)}
                        </td>
                      </tr>
                    </tbody>
                  </table>
                </div>
              </div>

              {/* Customer / Supplier Bordered Box */}
              <div className="flex items-start gap-3">
                <p className="text-[11px] font-bold text-slate-900 w-24 shrink-0 pt-0.5">
                  {payload.kind === "purchase-invoice" ? "Supplier" : "Customer"} &nbsp;:
                </p>
                <div className="space-y-1 flex-1 max-w-md">
                  <p className="text-[11px] font-bold text-slate-900">
                    {payload.kind === "purchase-invoice"
                      ? payload.supplierName
                      : `${payload.kind === "thermal-receipt" && payload.customerCode ? `${payload.customerCode} - ` : ""}${payload.customerName}`}
                  </p>
                  <div className="border border-slate-700 px-2.5 py-2 text-[11px] min-h-[42px] text-slate-800">
                    <p className="font-medium">
                      {payload.kind === "purchase-invoice" ? payload.supplierName : payload.customerName}
                    </p>
                    {payload.kind === "tanda-terima" && (
                      <p className="text-[10px] text-slate-600">
                        {payload.ticket.device_type_name ? `${payload.ticket.device_type_name} • ` : ""}
                        {payload.brandName} {payload.ticket.device_model}
                        {payload.ticket.serial_number ? ` (SN: ${payload.ticket.serial_number})` : ""}
                        {payload.ticket.asset_label ? ` • ${payload.ticket.asset_label}` : ""}
                      </p>
                    )}
                    {payload.kind === "thermal-receipt" && payload.ticketNumber && (
                      <p className="text-[10px] text-slate-600">Ref. Tanda Terima: {payload.ticketNumber}</p>
                    )}
                  </div>
                </div>
              </div>

              {/* Table: Item | Item Description | Qty | Unit Price | Amount */}
              <table className="w-full text-[11px] border-t border-b border-slate-800">
                <thead>
                  <tr className="border-b border-slate-800 text-slate-900">
                    <th className="py-1.5 px-2 text-left font-normal w-[28%]">Item</th>
                    <th className="py-1.5 px-2 text-left font-normal w-[36%]">Item Description</th>
                    <th className="py-1.5 px-2 text-center font-normal w-[8%]">Qty</th>
                    <th className="py-1.5 px-2 text-right font-normal w-[14%]">Unit Price</th>
                    <th className="py-1.5 px-2 text-right font-normal w-[14%]">Amount</th>
                  </tr>
                </thead>
                <tbody>
                  {payload.kind === "thermal-receipt" ? (
                    payload.invoice.items.map((it) => (
                      <tr key={it.id} className="align-top">
                        <td className="py-1.5 px-2 text-slate-900">{it.description}</td>
                        <td className="py-1.5 px-2 text-slate-700">
                          {it.description}
                          {it.warranty_days > 0 ? ` (Grs ${formatWarrantyDays(it.warranty_days)})` : ""}
                        </td>
                        <td className="py-1.5 px-2 text-center">{it.quantity}</td>
                        <td className="py-1.5 px-2 text-right">{fmtNum(it.unit_price)}</td>
                        <td className="py-1.5 px-2 text-right">{fmtNum(it.line_total)}</td>
                      </tr>
                    ))
                  ) : payload.kind === "tanda-terima" ? (
                    <>
                      <tr className="align-top">
                        <td className="py-1.5 px-2">{payload.brandName} {payload.ticket.device_model}</td>
                        <td className="py-1.5 px-2">{payload.ticket.initial_complaint}</td>
                        <td className="py-1.5 px-2 text-center">1</td>
                        <td className="py-1.5 px-2 text-right">
                          {fmtNum(Number(payload.ticket.estimated_service_fee) + Number(payload.ticket.estimated_part_cost))}
                        </td>
                        <td className="py-1.5 px-2 text-right">
                          {fmtNum(Number(payload.ticket.estimated_service_fee) + Number(payload.ticket.estimated_part_cost))}
                        </td>
                      </tr>
                      {payload.ticket.accessories_included && (
                        <tr>
                          <td colSpan={5} className="py-1 px-2 text-[10px] text-slate-600">
                            Kelengkapan: {payload.ticket.accessories_included}
                          </td>
                        </tr>
                      )}
                      {tpl.showInitialCheck && payload.ticket.physical_condition_notes && (
                        <tr>
                          <td colSpan={5} className="py-1 px-2 text-[10px] text-slate-600">
                            Pengecekan Awal: {payload.ticket.physical_condition_notes}
                          </td>
                        </tr>
                      )}
                    </>
                  ) : (
                    payload.invoice.items.map((it) => (
                      <tr key={it.id} className="align-top">
                        <td className="py-1.5 px-2">{it.description}</td>
                        <td className="py-1.5 px-2 text-slate-700">{it.description}</td>
                        <td className="py-1.5 px-2 text-center">{it.quantity}</td>
                        <td className="py-1.5 px-2 text-right">{fmtNum(it.unit_price)}</td>
                        <td className="py-1.5 px-2 text-right">{fmtNum(it.line_total)}</td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>

              {/* 3-Zone Footer */}
              <div className="pt-6 grid grid-cols-12 gap-3 items-end text-[11px]">
                {/* Left: Keterangan & Garansi Box */}
                <div className="col-span-5 border border-slate-800 flex flex-col min-h-[92px]">
                  <div className="border-b border-slate-800 px-2 py-0.5 text-[11px]">Keterangan:</div>
                  <div className="flex-1 p-2 flex items-end justify-between gap-2">
                    <div className="space-y-1 text-[10px] text-slate-700">
                      {payload.kind === "tanda-terima" && (
                        <>
                          <p>Est. Pengerjaan: <strong>{payload.ticket.estimated_duration || "-"}</strong></p>
                          {!payload.ticket.unit_left_at_shop && (
                            <p className="font-semibold text-amber-800">Indent Part (Unit belum di toko)</p>
                          )}
                        </>
                      )}
                      {tpl.companyBankInfo && <p>Rek: {tpl.companyBankInfo}</p>}
                      <p className="pt-1 text-[11px] text-slate-900">
                        {payload.kind === "thermal-receipt" ? (
                          (() => {
                            const maxW = Math.max(0, ...payload.invoice.items.map((i) => i.warranty_days || 0));
                            return maxW > 0 ? `Garansi: ${formatWarrantyDays(maxW)}` : "Garansi: ________ Bulan / Hari";
                          })()
                        ) : (
                          "Garansi: ________ Bulan / Hari"
                        )}
                      </p>
                    </div>
                    {primaryQrUrl && (
                      <div className="text-center shrink-0">
                        <img src={primaryQrUrl} alt="QR" className="w-14 h-14 mx-auto" />
                        <p className="text-[7px] text-slate-500">
                          {payload.kind === "tanda-terima" ? "Cek Status" : "QR Dokumen"}
                        </p>
                      </div>
                    )}
                  </div>
                </div>

                {/* Center: Status + QRIS + Admin Signature */}
                <div className="col-span-3 text-center flex flex-col items-center justify-end min-h-[92px]">
                  <p className="font-medium text-slate-900 mb-1">
                    {payload.kind === "thermal-receipt"
                      ? payload.invoice.status === "PAID"
                        ? "Lunas"
                        : payload.invoice.status === "PARTIAL"
                        ? "Sebagian"
                        : payload.invoice.status === "VOIDED"
                        ? "Batal/Void"
                        : "Belum Lunas"
                      : payload.kind === "tanda-terima"
                      ? payload.ticket.unit_left_at_shop
                        ? "Diterima"
                        : "Indent DP"
                      : payload.invoice.status}
                  </p>
                  {paymentQrisUrl && (
                    <img src={paymentQrisUrl} alt="QRIS" className="w-12 h-12 mb-1 object-contain" />
                  )}
                  <div className="w-24 border-t border-slate-800 pt-0.5 text-[10px]">
                    {user?.full_name ?? "Admin"}
                  </div>
                </div>

                {/* Right: Totals */}
                <div className="col-span-4 space-y-1 text-[11px]">
                  {payload.kind === "thermal-receipt" ? (
                    <>
                      <div className="flex justify-between">
                        <span>Biaya Kirim :</span>
                        <span>0</span>
                      </div>
                      <div className="flex justify-between">
                        <span>Sub Total :</span>
                        <span>
                          {fmtNum(
                            Number(payload.invoice.service_subtotal) +
                              Number(payload.invoice.parts_subtotal)
                          )}
                        </span>
                      </div>
                      <div className="flex justify-between">
                        <span>Discount :</span>
                        <span>{fmtNum(payload.invoice.discount_amount)}</span>
                      </div>
                      {Number(payload.invoice.dp_deducted_amount) > 0 && (
                        <div className="flex justify-between text-emerald-700">
                          <span>Potong DP :</span>
                          <span>-{fmtNum(payload.invoice.dp_deducted_amount)}</span>
                        </div>
                      )}
                      <div className="flex justify-between font-bold text-xs pt-1 border-t border-slate-300">
                        <span>Total Invoice :</span>
                        <span>{fmtNum(payload.invoice.net_payable_amount)}</span>
                      </div>
                    </>
                  ) : payload.kind === "tanda-terima" ? (
                    Number(payload.ticket.estimated_part_cost) <= 0 ? (
                      <div className="flex justify-between font-bold text-xs pt-1 border-t border-slate-300">
                        <span>Estimasi Biaya :</span>
                        <span>
                          {Number(payload.ticket.estimated_service_fee) > 0
                            ? fmtNum(payload.ticket.estimated_service_fee)
                            : "Menunggu diagnosa"}
                        </span>
                      </div>
                    ) : (
                      <>
                        <div className="flex justify-between">
                          <span>Est. Jasa :</span>
                          <span>{fmtNum(payload.ticket.estimated_service_fee)}</span>
                        </div>
                        <div className="flex justify-between">
                          <span>Est. Part :</span>
                          <span>{fmtNum(payload.ticket.estimated_part_cost)}</span>
                        </div>
                        <div className="flex justify-between font-bold text-xs pt-1 border-t border-slate-300">
                          <span>Total Estimasi :</span>
                          <span>
                            {fmtNum(
                              Number(payload.ticket.estimated_service_fee) +
                                Number(payload.ticket.estimated_part_cost)
                            )}
                          </span>
                        </div>
                      </>
                    )
                  ) : (
                    <>
                      <div className="flex justify-between">
                        <span>Biaya Kirim :</span>
                        <span>{fmtNum(payload.invoice.shipping_cost)}</span>
                      </div>
                      <div className="flex justify-between">
                        <span>Sub Total :</span>
                        <span>{fmtNum(payload.invoice.subtotal)}</span>
                      </div>
                      <div className="flex justify-between font-bold text-xs pt-1 border-t border-slate-300">
                        <span>Total Invoice :</span>
                        <span>{fmtNum(payload.invoice.total_amount)}</span>
                      </div>
                    </>
                  )}
                </div>
              </div>

              <p className="text-center text-[9px] text-slate-500 pt-2 border-t border-dashed border-slate-200">
                {tpl.footerNote}
              </p>
            </div>
          ) : (
            /* ===== Compact Thermal 80mm Fallback ===== */
            <div className={`print-target bg-white border border-slate-300 p-4 space-y-3 ${paperClass}`}>
              <div className="text-center border-b border-dashed border-slate-400 pb-2">
                {tpl.companyLogoDataUrl && (
                  <img src={tpl.companyLogoDataUrl} alt="Logo" className="h-10 mx-auto mb-1 object-contain" />
                )}
                <p className="font-bold text-sm">{tpl.companyName}</p>
                <p className="text-[10px] text-slate-600">{tpl.companyAddress}</p>
                {cpLines.map((ln) => (
                  <p key={ln} className="text-[10px] text-slate-600">{ln}</p>
                ))}
                <p className="mt-1 font-bold">
                  {payload.kind === "thermal-receipt"
                    ? "SALES INVOICE"
                    : payload.kind === "tanda-terima"
                    ? "TANDA TERIMA SERVIS"
                    : "FAKTUR PEMBELIAN"}
                </p>
                <p className="font-mono">
                  {payload.kind === "tanda-terima" ? payload.ticket.ticket_number : payload.invoice.invoice_number}
                </p>
                <p>{formatDateTime(payload.kind === "tanda-terima" ? payload.ticket.created_at : payload.invoice.created_at)}</p>
              </div>
              {payload.kind === "thermal-receipt" && (
                <>
                  <p>Customer: <strong>{payload.customerName}</strong></p>
                  <div className="border-t border-b border-dashed border-slate-400 py-2 space-y-1">
                    {payload.invoice.items.map((item) => (
                      <div key={item.id}>
                        <p className="font-semibold">{item.description}</p>
                        <div className="flex justify-between">
                          <span>{item.quantity}x {fmtNum(item.unit_price)}</span>
                          <span>{fmtNum(item.line_total)}</span>
                        </div>
                      </div>
                    ))}
                  </div>
                  <div className="flex justify-between font-bold">
                    <span>Total Invoice</span>
                    <span>{formatIDR(payload.invoice.net_payable_amount)}</span>
                  </div>
                </>
              )}
              {payload.kind === "tanda-terima" && (
                <div className="space-y-1">
                  <p>Customer: <strong>{payload.customerName}</strong></p>
                  <p>{payload.brandName} {payload.ticket.device_model}</p>
                  <p>Keluhan: {payload.ticket.initial_complaint}</p>
                  <p>Kelengkapan: {payload.ticket.accessories_included || "-"}</p>
                  <p className="font-bold">Est: {formatIDR(Number(payload.ticket.estimated_service_fee) + Number(payload.ticket.estimated_part_cost))}</p>
                </div>
              )}
              {payload.kind === "purchase-invoice" && (
                <>
                  <p>Supplier: <strong>{payload.supplierName}</strong></p>
                  <div className="flex justify-between font-bold">
                    <span>Total</span>
                    <span>{formatIDR(payload.invoice.total_amount)}</span>
                  </div>
                </>
              )}
              {(primaryQrUrl || paymentQrisUrl) && (
                <div className="pt-2 border-t border-dashed border-slate-400 flex justify-around text-center">
                  {primaryQrUrl && <img src={primaryQrUrl} alt="QR" className="w-16 h-16" />}
                  {paymentQrisUrl && <img src={paymentQrisUrl} alt="QRIS" className="w-16 h-16" />}
                </div>
              )}
              <p className="text-center text-[9px] text-slate-600 border-t border-dashed border-slate-300 pt-2">
                {tpl.footerNote}
              </p>
            </div>
          )}
        </div>

        <div className="no-print px-4 py-3 border-t border-slate-200 flex flex-wrap justify-end gap-2">
          <button
            type="button"
            onClick={onClose}
            className="px-4 py-2 text-xs font-medium rounded-lg border border-slate-300 text-slate-700 hover:bg-slate-50"
          >
            Tutup
          </button>
          <button
            type="button"
            disabled={exporting}
            onClick={() => void handleExportPdf()}
            className="px-4 py-2 text-xs font-semibold rounded-lg border border-emerald-600 text-emerald-700 hover:bg-emerald-50 flex items-center gap-1.5"
          >
            <FileDown className="h-4 w-4" />
            {exporting ? "Membuat PDF..." : "Export PDF"}
          </button>
          <button
            type="button"
            onClick={() => window.print()}
            className="px-4 py-2 text-xs font-semibold rounded-lg bg-brand-600 text-white hover:bg-brand-700 flex items-center gap-1.5"
          >
            <Printer className="h-4 w-4" />
            Cetak
          </button>
        </div>
      </div>
    </div>
  );
}
