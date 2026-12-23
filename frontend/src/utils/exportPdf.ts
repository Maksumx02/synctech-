import { jsPDF } from "jspdf";
import type { PrintPayload } from "../components/PrintModal";
import { qrApi } from "../services/endpoints";
import type { InvoiceTemplateConfig } from "../stores/invoiceTemplateStore";
import { formatWarrantyDays } from "./duration";
import { formatDateTime } from "./format";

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

async function fetchQrDataUrl(path: string | null): Promise<string | null> {
  if (!path) return null;
  try {
    const blobUrl = await qrApi.fetchPngBlobUrl(path);
    const res = await fetch(blobUrl);
    const blob = await res.blob();
    URL.revokeObjectURL(blobUrl);
    return await new Promise<string>((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(String(reader.result));
      reader.onerror = reject;
      reader.readAsDataURL(blob);
    });
  } catch {
    return null;
  }
}

function splitContactLines(phone: string): string[] {
  return phone
    .split("|")
    .map((s) => s.trim())
    .filter(Boolean);
}

/** Export dokumen transaksi (Sales Invoice, Tanda Terima, Faktur Pembelian, Label QR) menjadi file PDF. */
export async function exportDocumentPdf(
  payload: PrintPayload,
  tpl: InvoiceTemplateConfig,
  preparedBy = "Admin"
): Promise<void> {
  if (payload.kind === "qr-label") {
    const [w, h] = payload.size === "40x30" ? [40, 30] : [30, 20];
    const doc = new jsPDF({ orientation: "landscape", unit: "mm", format: [w, h] });
    const qrImg = await fetchQrDataUrl(payload.qrPath);
    doc.setFont("helvetica", "bold");
    doc.setFontSize(6);
    doc.text(tpl.companyName, w / 2, 3.2, { align: "center" });
    doc.setFont("helvetica", "normal");
    doc.setFontSize(5);
    doc.text(payload.title.slice(0, 26), w / 2, 5.5, { align: "center" });
    if (qrImg) {
      const qs = payload.size === "40x30" ? 15 : 10;
      doc.addImage(qrImg, "PNG", (w - qs) / 2, 6.2, qs, qs);
      doc.setFont("courier", "bold");
      doc.setFontSize(4.8);
      doc.text(payload.codeText, w / 2, 6.2 + qs + 2.4, { align: "center" });
      doc.setFont("helvetica", "normal");
      doc.setFontSize(4.2);
      doc.text(payload.subtitle.slice(0, 30), w / 2, 6.2 + qs + 4.4, { align: "center" });
    }
    doc.save(`${payload.codeText || "label-qr"}.pdf`);
    return;
  }

  // Format A5 Landscape (210x148mm) sesuai contoh invoice Synctech Solution, atau A4 Portrait
  const isThermal = tpl.paperSize === "80mm";
  const format: [number, number] | "a5" | "a4" = isThermal ? [80, 180] : tpl.paperSize === "A4" ? "a4" : "a5";
  const orientation = tpl.paperSize === "A5" ? "landscape" : "portrait";
  const doc = new jsPDF({ orientation, unit: "mm", format });
  const pw = doc.internal.pageSize.getWidth();
  const ph = doc.internal.pageSize.getHeight();

  if (isThermal) {
    let y = 6;
    doc.setFont("courier", "bold");
    doc.setFontSize(10);
    doc.text(tpl.companyName, pw / 2, y, { align: "center" });
    y += 4;
    doc.setFont("courier", "normal");
    doc.setFontSize(7);
    doc.text(tpl.companyAddress, pw / 2, y, { align: "center", maxWidth: pw - 8 });
    y += 5;
    splitContactLines(tpl.companyPhone).forEach((ln) => {
      doc.text(ln, pw / 2, y, { align: "center" });
      y += 3.2;
    });
    doc.line(4, y, pw - 4, y);
    y += 4;

    if (payload.kind === "thermal-receipt") {
      doc.setFont("courier", "bold");
      doc.text("SALES INVOICE", pw / 2, y, { align: "center" });
      y += 3.5;
      doc.text(payload.invoice.invoice_number, pw / 2, y, { align: "center" });
      y += 4;
      doc.setFont("courier", "normal");
      doc.text(`Pelanggan: ${payload.customerName}`, 4, y);
      y += 4;
      payload.invoice.items.forEach((it) => {
        doc.text(it.description.slice(0, 34), 4, y);
        y += 3.2;
        doc.text(`${it.quantity}x ${fmtNum(it.unit_price)}`, 4, y);
        doc.text(fmtNum(it.line_total), pw - 4, y, { align: "right" });
        y += 3.8;
      });
      doc.line(4, y, pw - 4, y);
      y += 4;
      doc.setFont("courier", "bold");
      doc.text("Total Invoice:", 4, y);
      doc.text(fmtNum(payload.invoice.grand_total), pw - 4, y, { align: "right" });
      y += 5;
      doc.save(`${payload.invoice.invoice_number}.pdf`);
      return;
    }

    const docNo =
      payload.kind === "tanda-terima" ? payload.ticket.ticket_number : payload.invoice.invoice_number;
    doc.setFont("courier", "bold");
    doc.text(payload.kind === "tanda-terima" ? "TANDA TERIMA SERVIS" : "FAKTUR PEMBELIAN", pw / 2, y, { align: "center" });
    y += 3.5;
    doc.text(docNo, pw / 2, y, { align: "center" });
    y += 5;
    doc.setFont("courier", "normal");
    doc.text(
      payload.kind === "tanda-terima"
        ? `Pelanggan: ${payload.customerName}`
        : `Pemasok: ${payload.supplierName}`,
      4,
      y
    );
    doc.save(`${docNo}.pdf`);
    return;
  }

  // ===== Layout Accurate 5 Synctech Solution (A5 Landscape / A4 Portrait) =====
  const m = 10;
  let y = 10;

  // Header kiri: Logo + Info Perusahaan
  let textStartX = m;
  if (tpl.companyLogoDataUrl) {
    try {
      doc.addImage(tpl.companyLogoDataUrl, "PNG", m, y - 2, 22, 18);
      textStartX = m + 25;
    } catch {
      textStartX = m;
    }
  }
  doc.setFont("helvetica", "bold");
  doc.setFontSize(13);
  doc.text(tpl.companyName, textStartX, y + 3);
  doc.setFont("helvetica", "normal");
  doc.setFontSize(8.5);
  doc.text(tpl.companyAddress, textStartX, y + 8);
  const cpLines = splitContactLines(tpl.companyPhone);
  cpLines.forEach((ln, idx) => {
    doc.text(ln, textStartX, y + 12.2 + idx * 3.8);
  });
  if (tpl.companyNpwp) {
    doc.setFontSize(7.5);
    doc.text(`NPWP: ${tpl.companyNpwp}`, textStartX, y + 12.2 + cpLines.length * 3.8);
  }

  // Header kanan: Judul & Nomor Dokumen
  const isSales = payload.kind === "thermal-receipt";
  const isReceipt = payload.kind === "tanda-terima";
  const heading = isSales ? "Sales Invoice" : isReceipt ? "Tanda Terima Servis" : "Purchase Invoice";
  const docNo = isSales
    ? payload.invoice.invoice_number
    : isReceipt
    ? payload.ticket.ticket_number
    : payload.invoice.invoice_number;
  const docDate = isSales
    ? fmtShortDate(payload.invoice.created_at)
    : isReceipt
    ? fmtShortDate(payload.ticket.created_at)
    : payload.invoice.invoice_date;

  doc.setFont("helvetica", "bold");
  doc.setFontSize(18);
  doc.text(heading, pw - m - 2, y + 4, { align: "right" });

  doc.setFont("helvetica", "normal");
  doc.setFontSize(8.5);
  const metaX = pw - 74;
  doc.text("Invoice No.", metaX, y + 11);
  doc.text(`:  ${docNo}`, metaX + 20, y + 11);
  doc.text("Invoice Date", metaX, y + 15.5);
  doc.text(`:  ${docDate}`, metaX + 20, y + 15.5);

  y = 33;

  // Customer / Supplier Box (persis gaya contoh invoice Accurate)
  const partyLabel = payload.kind === "purchase-invoice" ? "Supplier" : "Customer";
  const partyName = payload.kind === "purchase-invoice" ? payload.supplierName : payload.customerName;
  doc.setFont("helvetica", "bold");
  doc.setFontSize(8.5);
  doc.text(`${partyLabel}`, m, y);
  doc.text(`:  ${partyName}`, m + 20, y);

  y += 2;
  doc.setDrawColor(60);
  doc.setLineWidth(0.3);
  doc.rect(m + 20, y, 92, 13);
  doc.setFont("helvetica", "normal");
  doc.setFontSize(8);
  doc.text(partyName, m + 22, y + 4.5);
  if (isReceipt) {
    doc.text(
      `${payload.brandName} ${payload.ticket.device_model}${payload.ticket.serial_number ? ` (SN: ${payload.ticket.serial_number})` : ""}`,
      m + 22,
      y + 8.5,
      { maxWidth: 88 }
    );
    if (payload.ticket.asset_label) {
      doc.text(`Label: ${payload.ticket.asset_label}`, m + 22, y + 11.8);
    }
  } else if (isSales && payload.ticketNumber) {
    doc.text(`Ref. Tanda Terima: ${payload.ticketNumber}`, m + 22, y + 8.5);
  }

  y += 18;

  // Garis tabel Item | Item Description | Qty | Unit Price | Amount
  const colItem = m + 1;
  const colDesc = m + 56;
  const colQty = pw - m - 54;
  const colPrice = pw - m - 29;
  const colAmt = pw - m - 1;

  doc.setLineWidth(0.35);
  doc.line(m, y, pw - m, y);
  doc.setFont("helvetica", "normal");
  doc.setFontSize(8.5);
  doc.text("Item", colItem + 16, y + 4.5, { align: "center" });
  doc.text("Item Description", colDesc + 18, y + 4.5, { align: "center" });
  doc.text("Qty", colQty, y + 4.5, { align: "center" });
  doc.text("Unit Price", colPrice, y + 4.5, { align: "right" });
  doc.text("Amount", colAmt, y + 4.5, { align: "right" });
  y += 6.2;
  doc.line(m, y, pw - m, y);
  y += 4.5;

  const warrantyDaysMax = isSales
    ? Math.max(0, ...payload.invoice.items.map((i) => i.warranty_days || 0))
    : 0;

  doc.setFontSize(8);
  if (isSales) {
    payload.invoice.items.forEach((it) => {
      const desc = it.warranty_days > 0 ? `${it.description} (Grs ${formatWarrantyDays(it.warranty_days)})` : it.description;
      doc.text(it.description.slice(0, 30), colItem, y);
      doc.text(desc.slice(0, 44), colDesc, y);
      doc.text(String(it.quantity), colQty, y, { align: "center" });
      doc.text(fmtNum(it.unit_price), colPrice, y, { align: "right" });
      doc.text(fmtNum(it.line_total), colAmt, y, { align: "right" });
      y += 4.8;
    });
  } else if (isReceipt) {
    const estTotal = Number(payload.ticket.estimated_service_fee) + Number(payload.ticket.estimated_part_cost);
    doc.text(`${payload.brandName} ${payload.ticket.device_model}`.slice(0, 30), colItem, y);
    doc.text(payload.ticket.initial_complaint.slice(0, 44), colDesc, y);
    doc.text("1", colQty, y, { align: "center" });
    doc.text(fmtNum(estTotal), colPrice, y, { align: "right" });
    doc.text(fmtNum(estTotal), colAmt, y, { align: "right" });
    y += 5;
    if (payload.ticket.accessories_included) {
      doc.setFontSize(7.5);
      doc.text(`Kelengkapan: ${payload.ticket.accessories_included}`, colItem, y, { maxWidth: pw - m * 2 });
      y += 4.5;
    }
    if (payload.ticket.physical_condition_notes && tpl.showInitialCheck) {
      doc.setFontSize(7.5);
      doc.text(`Cek Awal: ${payload.ticket.physical_condition_notes}`, colItem, y, { maxWidth: pw - m * 2 });
      y += 4.5;
    }
  } else {
    payload.invoice.items.forEach((it) => {
      doc.text(it.description.slice(0, 30), colItem, y);
      doc.text(it.description.slice(0, 44), colDesc, y);
      doc.text(String(it.quantity), colQty, y, { align: "center" });
      doc.text(fmtNum(it.unit_price), colPrice, y, { align: "right" });
      doc.text(fmtNum(it.line_total), colAmt, y, { align: "right" });
      y += 4.8;
    });
  }

  // Footer 3 zona (persis contoh Synctech Solution)
  const footerY = Math.max(y + 8, ph - 38);
  const qrData = isSales && tpl.showTrackingCode
    ? qrApi.invoiceWarrantyPath(payload.invoice.id)
    : isReceipt && tpl.showTrackingCode
    ? qrApi.ticketPublicPath(payload.ticket.id)
    : payload.kind === "purchase-invoice" && tpl.showTrackingCode
    ? qrApi.renderPath(payload.invoice.invoice_number)
    : null;
  const qrisPath =
    (isSales || isReceipt) && tpl.showPaymentQris && tpl.qrisPayload.trim()
      ? qrApi.renderPath(tpl.qrisPayload.trim())
      : null;

  const [primaryQrImg, qrisImg] = await Promise.all([
    fetchQrDataUrl(qrData),
    fetchQrDataUrl(qrisPath),
  ]);

  // Zona Kiri: Kotak Keterangan & Garansi
  doc.rect(m, footerY, 82, 22);
  doc.line(m, footerY + 5, m + 82, footerY + 5);
  doc.setFont("helvetica", "normal");
  doc.setFontSize(8);
  doc.text("Keterangan:", m + 2, footerY + 3.6);
  if (isReceipt) {
    doc.setFontSize(7);
    doc.text(`Est. Pengerjaan: ${payload.ticket.estimated_duration || "-"}`, m + 2, footerY + 9);
    if (!payload.ticket.unit_left_at_shop) {
      doc.text("Mode: Indent Part (Unit belum di toko)", m + 2, footerY + 12.5);
    }
  } else if (tpl.companyBankInfo) {
    doc.setFontSize(7);
    doc.text(`Rek: ${tpl.companyBankInfo}`, m + 2, footerY + 9, { maxWidth: 58 });
  }
  doc.setFontSize(8);
  const warrantyText =
    warrantyDaysMax > 0 ? `Garansi: ${formatWarrantyDays(warrantyDaysMax)}` : "Garansi: __________ Hari / Bulan";
  doc.text(warrantyText, m + 2, footerY + 19.5);

  // QR kecil di pojok kanan kotak keterangan atau di sebelah tanda tangan
  if (primaryQrImg) {
    doc.addImage(primaryQrImg, "PNG", m + 65, footerY + 5.6, 15, 15);
  }

  // Zona Tengah: Status + Garis Tanda Tangan + Nama Admin
  const centerX = m + 102;
  const statusLabel = isSales
    ? payload.invoice.status === "PAID"
      ? "Lunas"
      : payload.invoice.status === "PARTIAL"
      ? "Sebagian"
      : payload.invoice.status === "VOIDED"
      ? "Batal/Void"
      : "Belum Lunas"
    : isReceipt
    ? payload.ticket.unit_left_at_shop
      ? "Diterima"
      : "Indent DP"
    : payload.invoice.status;
  doc.setFont("helvetica", "normal");
  doc.setFontSize(8.5);
  doc.text(statusLabel, centerX, footerY + 4, { align: "center" });
  if (qrisImg) {
    doc.addImage(qrisImg, "PNG", centerX - 6.5, footerY + 5.2, 13, 13);
  }
  doc.line(centerX - 11, footerY + 19.5, centerX + 11, footerY + 19.5);
  doc.setFontSize(8);
  doc.text(preparedBy, centerX, footerY + 23.2, { align: "center" });

  // Zona Kanan: Ringkasan Total
  const lblX = pw - m - 36;
  const valX = pw - m;
  let ty = footerY + 4;
  doc.setFontSize(8.5);

  if (isSales) {
    const subTotal = Number(payload.invoice.service_subtotal) + Number(payload.invoice.parts_subtotal);
    doc.text("Biaya Kirim :", lblX, ty, { align: "right" });
    doc.text("0", valX, ty, { align: "right" });
    ty += 4.5;
    doc.text("Sub Total :", lblX, ty, { align: "right" });
    doc.text(fmtNum(subTotal), valX, ty, { align: "right" });
    ty += 4.5;
    doc.text("Discount :", lblX, ty, { align: "right" });
    doc.text(fmtNum(payload.invoice.discount_amount), valX, ty, { align: "right" });
    ty += 4.5;
    if (Number(payload.invoice.dp_deducted_amount) > 0) {
      doc.text("Potong DP :", lblX, ty, { align: "right" });
      doc.text(`-${fmtNum(payload.invoice.dp_deducted_amount)}`, valX, ty, { align: "right" });
      ty += 4.5;
    }
    doc.setFont("helvetica", "bold");
    doc.setFontSize(9.5);
    doc.text("Total Invoice :", lblX, ty + 1, { align: "right" });
    doc.text(fmtNum(payload.invoice.net_payable_amount), valX, ty + 1, { align: "right" });
  } else if (isReceipt) {
    const estService = Number(payload.ticket.estimated_service_fee);
    const estPart = Number(payload.ticket.estimated_part_cost);
    if (estPart <= 0) {
      doc.setFont("helvetica", "bold");
      doc.setFontSize(9.5);
      doc.text("Estimasi Biaya :", lblX, ty + 1, { align: "right" });
      doc.text(estService > 0 ? fmtNum(estService) : "Menunggu diagnosa", valX, ty + 1, { align: "right" });
    } else {
      doc.text("Est. Jasa :", lblX, ty, { align: "right" });
      doc.text(fmtNum(estService), valX, ty, { align: "right" });
      ty += 4.5;
      doc.text("Est. Part :", lblX, ty, { align: "right" });
      doc.text(fmtNum(estPart), valX, ty, { align: "right" });
      ty += 5.5;
      doc.setFont("helvetica", "bold");
      doc.setFontSize(9.5);
      doc.text("Total Estimasi :", lblX, ty, { align: "right" });
      doc.text(fmtNum(estService + estPart), valX, ty, { align: "right" });
    }
  } else {
    doc.text("Biaya Kirim :", lblX, ty, { align: "right" });
    doc.text(fmtNum(payload.invoice.shipping_cost), valX, ty, { align: "right" });
    ty += 4.5;
    doc.text("Sub Total :", lblX, ty, { align: "right" });
    doc.text(fmtNum(payload.invoice.subtotal), valX, ty, { align: "right" });
    ty += 5.5;
    doc.setFont("helvetica", "bold");
    doc.setFontSize(9.5);
    doc.text("Total Invoice :", lblX, ty, { align: "right" });
    doc.text(fmtNum(payload.invoice.total_amount), valX, ty, { align: "right" });
  }

  doc.setFont("helvetica", "normal");
  doc.setFontSize(6.5);
  doc.setTextColor(100);
  doc.text(tpl.footerNote, pw / 2, ph - 4.5, { align: "center", maxWidth: pw - m * 2 });

  doc.save(`${docNo}.pdf`);
}

/** Export tabel daftar / laporan keuangan ke PDF (A4 Landscape). */
export function exportTablePdf(opts: {
  filename: string;
  title: string;
  subtitle?: string;
  headers: string[];
  rows: Array<Array<string | number | null | undefined>>;
  companyName?: string;
  companyAddress?: string;
}): void {
  const doc = new jsPDF({ orientation: "landscape", unit: "mm", format: "a4" });
  const pw = doc.internal.pageSize.getWidth();
  const ph = doc.internal.pageSize.getHeight();
  const m = 12;

  let y = 12;
  doc.setFont("helvetica", "bold");
  doc.setFontSize(13);
  doc.text(opts.companyName || "Synctech Solution", m, y);
  doc.setFont("helvetica", "normal");
  doc.setFontSize(8);
  if (opts.companyAddress) doc.text(opts.companyAddress, m, y + 4.5);
  doc.text(`Dicetak: ${formatDateTime(new Date().toISOString())}`, pw - m, y, { align: "right" });

  y += 10;
  doc.setFont("helvetica", "bold");
  doc.setFontSize(11);
  doc.text(opts.title, m, y);
  if (opts.subtitle) {
    doc.setFont("helvetica", "normal");
    doc.setFontSize(8);
    doc.text(opts.subtitle, m, y + 4.5);
    y += 8;
  } else {
    y += 4;
  }

  const colCount = opts.headers.length || 1;
  const colW = (pw - m * 2) / colCount;

  const drawHeader = () => {
    doc.setFillColor(241, 245, 249);
    doc.rect(m, y, pw - m * 2, 7, "F");
    doc.setFont("helvetica", "bold");
    doc.setFontSize(7.5);
    doc.setTextColor(30, 41, 59);
    opts.headers.forEach((h, i) => {
      doc.text(String(h).slice(0, 26), m + i * colW + 1.5, y + 4.6);
    });
    y += 8;
    doc.setFont("helvetica", "normal");
    doc.setFontSize(7);
    doc.setTextColor(15, 23, 42);
  };

  drawHeader();

  opts.rows.forEach((row) => {
    if (y > ph - 14) {
      doc.addPage();
      y = 14;
      drawHeader();
    }
    row.forEach((cell, i) => {
      const txt = cell === null || cell === undefined ? "" : String(cell);
      doc.text(txt.slice(0, 34), m + i * colW + 1.5, y + 3.5);
    });
    doc.setDrawColor(226, 232, 240);
    doc.line(m, y + 5, pw - m, y + 5);
    y += 6;
  });

  doc.save(opts.filename.endsWith(".pdf") ? opts.filename : `${opts.filename}.pdf`);
}
