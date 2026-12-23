import { useEffect, useState } from "react";
import { FileDown, RotateCcw } from "lucide-react";
import { AppShell } from "../components/AppShell";
import { SettingTabs } from "../components/SettingTabs";
import { qrApi } from "../services/endpoints";
import { useAuthStore } from "../stores/authStore";
import { useInvoiceTemplateStore, type PaperSize } from "../stores/invoiceTemplateStore";
import { exportDocumentPdf } from "../utils/exportPdf";

export function DesainFakturPage() {
  const tpl = useInvoiceTemplateStore();
  const user = useAuthStore((s) => s.user);
  const [qrisPreview, setQrisPreview] = useState<string | null>(null);
  const [savedToast, setSavedToast] = useState(false);

  useEffect(() => {
    if (!tpl.showPaymentQris || !tpl.qrisPayload.trim()) {
      setQrisPreview(null);
      return;
    }
    let objectUrl: string | null = null;
    let cancelled = false;
    qrApi
      .fetchPngBlobUrl(qrApi.renderPath(tpl.qrisPayload.trim()))
      .then((url) => {
        if (cancelled) {
          URL.revokeObjectURL(url);
          return;
        }
        objectUrl = url;
        setQrisPreview(url);
      })
      .catch(() => {
        if (!cancelled) setQrisPreview(null);
      });
    return () => {
      cancelled = true;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [tpl.showPaymentQris, tpl.qrisPayload]);

  const flashSaved = () => {
    setSavedToast(true);
    window.setTimeout(() => setSavedToast(false), 1800);
  };

  return (
    <AppShell
      title="Desain Faktur"
      subtitle="Rancangan formulir cetak Faktur Penjualan & Tanda Terima (80mm / A5 / A4) termasuk elemen QRIS"
    >
      <SettingTabs />
      {savedToast && (
        <div className="mb-4 rounded-lg bg-emerald-50 border border-emerald-200 px-4 py-2 text-xs font-semibold text-emerald-800">
          Perubahan rancangan formulir otomatis tersimpan.
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-white rounded-xl border border-slate-200 p-5 space-y-4 h-fit">
          <div className="flex items-center justify-between">
            <h2 className="font-semibold text-sm text-slate-900">Pengaturan Tata Letak</h2>
            <button
              type="button"
              onClick={() => {
                tpl.resetTemplate();
                flashSaved();
              }}
              className="text-xs text-slate-600 hover:text-slate-900 flex items-center gap-1"
            >
              <RotateCcw className="h-3.5 w-3.5" /> Reset Default
            </button>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            <div>
              <label className="block text-xs text-slate-600 mb-1">Nama Toko / Usaha</label>
              <input value={tpl.companyName} onChange={(e) => { tpl.updateTemplate({ companyName: e.target.value }); flashSaved(); }} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
            </div>
            <div>
              <label className="block text-xs text-slate-600 mb-1">Subjudul / Bidang</label>
              <input value={tpl.companyTagline} onChange={(e) => { tpl.updateTemplate({ companyTagline: e.target.value }); flashSaved(); }} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
            </div>
            <div>
              <label className="block text-xs text-slate-600 mb-1">Alamat</label>
              <input value={tpl.companyAddress} onChange={(e) => { tpl.updateTemplate({ companyAddress: e.target.value }); flashSaved(); }} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
            </div>
            <div>
              <label className="block text-xs text-slate-600 mb-1">No. Telepon / WA</label>
              <input value={tpl.companyPhone} onChange={(e) => { tpl.updateTemplate({ companyPhone: e.target.value }); flashSaved(); }} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
            </div>
          </div>

          <div>
            <label className="block text-xs text-slate-600 mb-1">Ukuran Kertas Cetak</label>
            <div className="grid grid-cols-3 gap-2">
              {(["80mm", "A5", "A4"] as PaperSize[]).map((sz) => (
                <button
                  key={sz}
                  type="button"
                  onClick={() => { tpl.updateTemplate({ paperSize: sz }); flashSaved(); }}
                  className={`rounded-lg py-2 text-xs font-semibold border transition ${
                    tpl.paperSize === sz
                      ? "bg-brand-600 text-white border-brand-600"
                      : "bg-white text-slate-700 border-slate-300 hover:bg-slate-50"
                  }`}
                >
                  {sz === "80mm" ? "Thermal 80mm" : `Kertas ${sz}`}
                </button>
              ))}
            </div>
          </div>

          <div className="space-y-2 border-t border-slate-100 pt-3">
            <p className="text-xs font-semibold text-slate-700">Elemen pada Faktur &amp; Tanda Terima</p>
            {(
              [
                ["showTrackingCode", "Tampilkan kode lacak / garansi otomatis"],
                ["showPaymentQris", "Tampilkan elemen QRIS pembayaran"],
                ["showInitialCheck", "Tampilkan pengecekan awal pada Tanda Terima"],
                ["showSignatureBox", "Tampilkan kolom tanda tangan"],
                ["showInterruptionNote", "Tampilkan catatan pengambilan mendesak"],
              ] as const
            ).map(([key, label]) => (
              <label key={key} className="flex items-center gap-2 text-xs text-slate-700">
                <input
                  type="checkbox"
                  checked={tpl[key]}
                  onChange={(e) => { tpl.updateTemplate({ [key]: e.target.checked }); flashSaved(); }}
                />
                {label}
              </label>
            ))}
          </div>

          {tpl.showPaymentQris && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3 border-t border-slate-100 pt-3">
              <div>
                <label className="block text-xs text-slate-600 mb-1">Label QRIS</label>
                <input value={tpl.qrisLabel} onChange={(e) => { tpl.updateTemplate({ qrisLabel: e.target.value }); flashSaved(); }} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs" />
              </div>
              <div>
                <label className="block text-xs text-slate-600 mb-1">Payload / String QRIS Toko</label>
                <input value={tpl.qrisPayload} onChange={(e) => { tpl.updateTemplate({ qrisPayload: e.target.value }); flashSaved(); }} placeholder="00020101..." className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs font-mono" />
              </div>
            </div>
          )}

          <div>
            <label className="block text-xs text-slate-600 mb-1">Catatan Kaki / Syarat Garansi</label>
            <textarea value={tpl.footerNote} onChange={(e) => { tpl.updateTemplate({ footerNote: e.target.value }); flashSaved(); }} rows={3} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs" />
          </div>
        </div>

        {/* Live Preview (Accurate 5 Synctech Solution Sales Invoice) */}
        <div className="bg-slate-200 rounded-xl p-5 flex flex-col items-center gap-3 overflow-auto">
          <div className="w-full flex justify-end">
            <button
              type="button"
              onClick={() =>
                void exportDocumentPdf(
                  {
                    kind: "thermal-receipt",
                    customerName: "User",
                    customerCode: "58",
                    invoice: {
                      id: "demo",
                      invoice_number: "1314",
                      ticket_id: null,
                      customer_id: "demo",
                      warranty_qr_code: "WAR-DEMO",
                      service_subtotal: "5490000",
                      parts_subtotal: "0",
                      discount_amount: "0",
                      grand_total: "5490000",
                      dp_deducted_amount: "0",
                      net_payable_amount: "5490000",
                      paid_amount: "5490000",
                      receivable_amount: "0",
                      total_hpp: "0",
                      interruption_reason_snapshot: null,
                      status: "PAID",
                      void_reason: null,
                      created_at: new Date().toISOString(),
                      payment_splits: [],
                      items: [
                        { id: "1", item_type: "SERVICE_FEE", item_id: null, description: "Perbaikan printer canon G2010", quantity: 2, unit_price: "1320000", unit_hpp: "0", line_total: "2640000", warranty_days: 30, warranty_expires_at: null },
                        { id: "2", item_type: "SERVICE_FEE", item_id: null, description: "Perbaikan printer canon G1020", quantity: 1, unit_price: "850000", unit_hpp: "0", line_total: "850000", warranty_days: 30, warranty_expires_at: null },
                      ],
                    },
                  },
                  tpl,
                  user?.full_name ?? "Admin"
                )
              }
              className="rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white px-3 py-1.5 text-xs font-semibold flex items-center gap-1.5"
            >
              <FileDown className="h-3.5 w-3.5" /> Export Contoh PDF
            </button>
          </div>
          <div
            className={`bg-white shadow-lg border border-slate-300 p-5 space-y-3 ${
              tpl.paperSize === "80mm" ? "w-80 font-mono text-[11px]" : "w-full max-w-2xl font-sans text-[11px]"
            }`}
          >
            <div className="flex justify-between items-start gap-3">
              <div className="flex items-start gap-2.5">
                {tpl.companyLogoDataUrl ? (
                  <img src={tpl.companyLogoDataUrl} alt="Logo" className="h-12 w-12 object-contain shrink-0" />
                ) : (
                  <div className="h-11 w-11 rounded border-2 border-brand-900 flex items-center justify-center font-extrabold text-brand-900 text-xs shrink-0">
                    ST
                  </div>
                )}
                <div className="leading-snug">
                  <p className="font-bold text-sm text-slate-900">{tpl.companyName}</p>
                  <p className="text-[10px] text-slate-600">{tpl.companyAddress}</p>
                  <p className="text-[10px] text-slate-600">{tpl.companyPhone}</p>
                </div>
              </div>
              <div className="text-right shrink-0">
                <p className="text-lg font-extrabold text-slate-900">Sales Invoice</p>
                <p className="text-[10px] text-slate-600">Invoice No. : <span className="font-mono font-semibold">1314</span></p>
                <p className="text-[10px] text-slate-600">Invoice Date : 18 Dec 2026</p>
              </div>
            </div>
            <div className="flex items-start gap-2 text-[10px]">
              <span className="font-bold w-16 shrink-0">Customer :</span>
              <div className="border border-slate-700 px-2 py-1.5 w-60">58 - User</div>
            </div>
            <table className="w-full text-[10px] border-t border-b border-slate-800">
              <thead>
                <tr className="border-b border-slate-800">
                  <th className="py-1 text-left font-normal">Item</th>
                  <th className="py-1 text-left font-normal">Item Description</th>
                  <th className="py-1 text-center font-normal">Qty</th>
                  <th className="py-1 text-right font-normal">Unit Price</th>
                  <th className="py-1 text-right font-normal">Amount</th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <td className="py-1">Perbaikan printer canon G2010</td>
                  <td className="py-1">Perbaikan printer canon G2010</td>
                  <td className="py-1 text-center">2</td>
                  <td className="py-1 text-right">1.320.000</td>
                  <td className="py-1 text-right">2.640.000</td>
                </tr>
                <tr>
                  <td className="py-1">Perbaikan printer canon G1020</td>
                  <td className="py-1">Perbaikan printer canon G1020</td>
                  <td className="py-1 text-center">1</td>
                  <td className="py-1 text-right">850.000</td>
                  <td className="py-1 text-right">850.000</td>
                </tr>
              </tbody>
            </table>
            <div className="pt-3 grid grid-cols-12 gap-2 items-end text-[10px]">
              <div className="col-span-5 border border-slate-800 min-h-[64px] flex flex-col justify-between">
                <div className="border-b border-slate-800 px-1.5 py-0.5">Keterangan:</div>
                <div className="px-1.5 py-1 flex items-end justify-between">
                  <span>Garansi: 30 Hari</span>
                  {tpl.showTrackingCode && (
                    <div className="w-10 h-10 border border-slate-300 bg-slate-50 flex items-center justify-center text-[7px] text-slate-500">
                      QR
                    </div>
                  )}
                </div>
              </div>
              <div className="col-span-3 text-center flex flex-col items-center">
                <p className="mb-1">Lunas</p>
                {tpl.showPaymentQris && qrisPreview && (
                  <img src={qrisPreview} alt="QRIS" className="w-10 h-10 mb-1" />
                )}
                <div className="w-16 border-t border-slate-800 pt-0.5">{user?.full_name ?? "Admin"}</div>
              </div>
              <div className="col-span-4 space-y-0.5">
                <div className="flex justify-between"><span>Biaya Kirim :</span><span>0</span></div>
                <div className="flex justify-between"><span>Sub Total :</span><span>3.490.000</span></div>
                <div className="flex justify-between"><span>Discount :</span><span>0</span></div>
                <div className="flex justify-between font-bold border-t border-slate-300 pt-0.5"><span>Total Invoice :</span><span>3.490.000</span></div>
              </div>
            </div>
            <p className="text-center text-[8px] text-slate-500 border-t border-dashed border-slate-200 pt-1.5">
              {tpl.footerNote}
            </p>
          </div>
        </div>
      </div>
    </AppShell>
  );
}
