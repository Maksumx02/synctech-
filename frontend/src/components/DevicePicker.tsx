import { useEffect, useState } from "react";
import { History, Laptop, Plus, Printer, ScanLine, Search } from "lucide-react";
import { masterApi, qrApi } from "../services/endpoints";
import type { CustomerDevice, CustomerDeviceHistory } from "../types/api";
import { ADMIN_ORDER_STATUS_META, formatDateTime } from "../utils/format";
import { ScanSearchModal } from "./ScanSearchModal";

interface DevicePickerProps {
  devices: CustomerDevice[];
  selectedCustomerId: string;
  selectedDevice: CustomerDevice | null;
  isNewMode: boolean;
  onSelectExisting: (device: CustomerDevice) => void;
  onSwitchNew: () => void;
  onPrintSticker: (device: CustomerDevice) => void;
}

function MiniQrThumb({ data }: { data: string }) {
  const [url, setUrl] = useState<string | null>(null);
  useEffect(() => {
    if (!data) {
      setUrl(null);
      return;
    }
    let active = true;
    let blobUrl: string | null = null;
    qrApi
      .fetchPngBlobUrl(qrApi.renderPath(data))
      .then((res) => {
        if (!active) {
          URL.revokeObjectURL(res);
          return;
        }
        blobUrl = res;
        setUrl(res);
      })
      .catch(() => {
        if (active) setUrl(null);
      });
    return () => {
      active = false;
      if (blobUrl) URL.revokeObjectURL(blobUrl);
    };
  }, [data]);

  return (
    <div className="h-[52px] w-[52px] shrink-0 rounded border border-slate-200 bg-white flex items-center justify-center overflow-hidden">
      {url ? (
        <img src={url} alt={data} className="h-12 w-12 object-contain" />
      ) : (
        <span className="text-[9px] font-mono text-slate-400">QR</span>
      )}
    </div>
  );
}

/** Pemilih Unit Perangkat Pelanggan: Scan/Cari Unit Lama (riwayat lintas tahun) atau + Unit Baru. */
export function DevicePicker({
  devices,
  selectedCustomerId,
  selectedDevice,
  isNewMode,
  onSelectExisting,
  onSwitchNew,
  onPrintSticker,
}: DevicePickerProps) {
  const [query, setQuery] = useState("");
  const [scanOpen, setScanOpen] = useState(false);
  const [scanMsg, setScanMsg] = useState<string | null>(null);
  const [history, setHistory] = useState<CustomerDeviceHistory | null>(null);
  const [loadingHistory, setLoadingHistory] = useState(false);

  useEffect(() => {
    if (!selectedDevice) {
      setHistory(null);
      return;
    }
    let active = true;
    setLoadingHistory(true);
    masterApi
      .getDeviceHistory(selectedDevice.id)
      .then((res) => {
        if (active) setHistory(res);
      })
      .catch(() => {
        if (active) setHistory(null);
      })
      .finally(() => {
        if (active) setLoadingHistory(false);
      });
    return () => {
      active = false;
    };
  }, [selectedDevice?.id]);

  const q = query.trim().toLowerCase();
  const prioritized = [...devices].sort((a, b) => {
    const aOwn = selectedCustomerId && a.customer_id === selectedCustomerId ? 1 : 0;
    const bOwn = selectedCustomerId && b.customer_id === selectedCustomerId ? 1 : 0;
    return bOwn - aOwn;
  });

  const filtered = prioritized.filter((d) => {
    if (!q) {
      // Tanpa kata kunci, tampilkan unit milik pelanggan terpilih (atau 6 unit terbaru)
      return selectedCustomerId ? d.customer_id === selectedCustomerId : true;
    }
    return (
      d.device_code.toLowerCase().includes(q) ||
      d.device_model.toLowerCase().includes(q) ||
      d.brand_name.toLowerCase().includes(q) ||
      (d.serial_number ?? "").toLowerCase().includes(q) ||
      (d.asset_label ?? "").toLowerCase().includes(q) ||
      d.customer_name.toLowerCase().includes(q)
    );
  });

  const handleScanned = (raw: string) => {
    const k = raw.trim().toLowerCase();
    const hit = devices.find(
      (d) => d.device_code.toLowerCase() === k || (d.serial_number ?? "").toLowerCase() === k
    );
    if (hit) {
      setScanMsg(null);
      setQuery("");
      onSelectExisting(hit);
    } else {
      setScanMsg(`Stiker QR "${raw}" belum terdaftar. Silakan daftarkan sebagai Unit Baru.`);
      setQuery(raw);
    }
  };

  return (
    <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-4 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Laptop className="h-4 w-4 text-brand-600" />
          <p className="text-xs font-bold text-slate-900">Identitas Unit / Riwayat Barang Servis</p>
        </div>
        <div className="flex gap-1.5">
          <button
            type="button"
            onClick={() => {
              if (isNewMode && devices.length > 0 && selectedDevice) {
                onSelectExisting(selectedDevice);
              } else if (isNewMode && filtered.length > 0) {
                onSelectExisting(filtered[0]);
              }
            }}
            className={`rounded-lg px-2.5 py-1 text-[11px] font-semibold border transition ${
              !isNewMode
                ? "bg-brand-600 text-white border-brand-600"
                : "bg-white text-slate-700 border-slate-300 hover:bg-slate-50"
            }`}
          >
            Unit Terdaftar
          </button>
          <button
            type="button"
            onClick={onSwitchNew}
            className={`rounded-lg px-2.5 py-1 text-[11px] font-semibold border inline-flex items-center gap-1 transition ${
              isNewMode
                ? "bg-emerald-600 text-white border-emerald-600"
                : "bg-white text-slate-700 border-slate-300 hover:bg-slate-50"
            }`}
          >
            <Plus className="h-3 w-3" /> Unit Baru
          </button>
        </div>
      </div>

      {!isNewMode && (
        <div className="space-y-3">
          <div className="flex gap-1.5">
            <div className="relative flex-1">
              <Search className="h-3.5 w-3.5 text-slate-400 absolute left-2.5 top-2.5" />
              <input
                value={query}
                onChange={(e) => {
                  setQuery(e.target.value);
                  setScanMsg(null);
                }}
                placeholder="Cari / scan stiker QR unit (DEV-...), SN, merk, atau label pabrik..."
                className="w-full rounded-lg border border-slate-300 bg-white pl-8 pr-3 py-2 text-xs focus:border-brand-500 focus:outline-none"
              />
            </div>
            <button
              type="button"
              onClick={() => setScanOpen(true)}
              className="rounded-lg border border-slate-300 bg-white hover:bg-slate-50 px-3 py-2 text-xs font-medium text-slate-700 inline-flex items-center gap-1.5 shrink-0"
              title="Scan Stiker QR Unit"
            >
              <ScanLine className="h-3.5 w-3.5 text-brand-600" />
              <span className="hidden sm:inline">Scan Stiker</span>
            </button>
          </div>

          {scanMsg && (
            <p className="text-[11px] text-amber-800 bg-amber-50 border border-amber-200 rounded px-2.5 py-1.5">
              {scanMsg}
            </p>
          )}

          {selectedDevice ? (
            <div className="rounded-xl border border-brand-200 bg-white p-3 space-y-3">
              <div className="flex items-center gap-3">
                <MiniQrThumb data={selectedDevice.device_code} />
                <div className="flex-1 min-w-0">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="font-mono text-xs font-bold text-brand-700">{selectedDevice.device_code}</span>
                    {selectedDevice.asset_label && (
                      <span className="rounded-full bg-indigo-100 text-indigo-800 px-2 py-0.5 text-[10px] font-semibold">
                        {selectedDevice.asset_label}
                      </span>
                    )}
                    <span className="rounded-full bg-slate-100 text-slate-700 px-2 py-0.5 text-[10px] font-semibold">
                      {history?.device.ticket_count ?? selectedDevice.ticket_count}× servis
                    </span>
                  </div>
                  <p className="text-xs font-semibold text-slate-900">
                    {selectedDevice.brand_name} {selectedDevice.device_model}
                    {selectedDevice.serial_number ? ` • SN: ${selectedDevice.serial_number}` : ""}
                  </p>
                  <p className="text-[11px] text-slate-500">Milik: {selectedDevice.customer_name}</p>
                </div>
                <div className="flex flex-col sm:flex-row gap-1 shrink-0">
                  <button
                    type="button"
                    onClick={() => onPrintSticker(selectedDevice)}
                    className="rounded-lg border border-slate-300 bg-white hover:bg-slate-50 px-2.5 py-1.5 text-[11px] font-medium text-slate-700 inline-flex items-center gap-1"
                  >
                    <Printer className="h-3.5 w-3.5" /> Stiker
                  </button>
                  <button
                    type="button"
                    onClick={onSwitchNew}
                    className="rounded-lg border border-slate-300 bg-white hover:bg-slate-50 px-2.5 py-1.5 text-[11px] font-medium text-slate-700"
                  >
                    Ganti
                  </button>
                </div>
              </div>

              <div className="border-t border-slate-100 pt-2.5">
                <p className="text-[11px] font-bold text-slate-700 flex items-center gap-1.5 mb-2">
                  <History className="h-3.5 w-3.5 text-brand-600" />
                  Riwayat Servis Unit Ini
                </p>
                {loadingHistory ? (
                  <p className="text-[11px] text-slate-400">Memuat riwayat servis...</p>
                ) : history && history.tickets.length > 0 ? (
                  <div className="max-h-40 overflow-y-auto space-y-1.5 pr-1">
                    {history.tickets.map((t) => (
                      <div key={t.id} className="rounded-lg bg-slate-50 border border-slate-100 px-2.5 py-2 text-[11px]">
                        <div className="flex flex-wrap items-center justify-between gap-1">
                          <span className="font-mono font-semibold text-slate-800">{t.ticket_number}</span>
                          <div className="flex items-center gap-1.5">
                            <span className="text-[10px] text-slate-500">{formatDateTime(t.created_at)}</span>
                            <span className={`rounded-full px-1.5 py-0.5 text-[9px] font-semibold ${ADMIN_ORDER_STATUS_META[t.status].badgeClass}`}>
                              {ADMIN_ORDER_STATUS_META[t.status].label}
                            </span>
                          </div>
                        </div>
                        <p className="text-slate-700 mt-0.5">Keluhan: {t.initial_complaint}</p>
                        {(t.diagnosis_damage || t.diagnosis_action) && (
                          <p className="text-slate-500 mt-0.5">
                            Diagnosa: {[t.diagnosis_damage, t.diagnosis_action, t.diagnosis_ic_location].filter(Boolean).join(" • ")}
                          </p>
                        )}
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="text-[11px] text-slate-400">Belum ada kunjungan servis sebelumnya untuk unit ini.</p>
                )}
              </div>
            </div>
          ) : (
            <div className="max-h-44 overflow-y-auto rounded-lg border border-slate-200 bg-white divide-y divide-slate-100">
              {filtered.slice(0, 12).map((d) => (
                <button
                  key={d.id}
                  type="button"
                  onClick={() => onSelectExisting(d)}
                  className="w-full px-3 py-2 text-left hover:bg-brand-50 flex items-center justify-between gap-2 text-xs"
                >
                  <div className="min-w-0">
                    <p className="font-semibold text-slate-900 truncate">
                      {d.brand_name} {d.device_model}
                      {d.asset_label ? ` — ${d.asset_label}` : ""}
                    </p>
                    <p className="text-[11px] text-slate-500 truncate">
                      <span className="font-mono font-semibold text-brand-700">{d.device_code}</span>
                      {d.serial_number ? ` • SN: ${d.serial_number}` : ""} • {d.customer_name}
                    </p>
                  </div>
                  <span className="rounded-full bg-slate-100 text-slate-600 px-2 py-0.5 text-[10px] font-semibold shrink-0">
                    {d.ticket_count}× servis
                  </span>
                </button>
              ))}
              {filtered.length === 0 && (
                <div className="px-3 py-3 text-center text-xs text-slate-500 space-y-1">
                  <p>
                    {selectedCustomerId
                      ? "Belum ada unit terdaftar untuk pelanggan ini."
                      : "Pilih pelanggan atau scan stiker QR unit yang pernah servis."}
                  </p>
                  <button type="button" onClick={onSwitchNew} className="text-emerald-700 font-semibold hover:underline">
                    + Daftarkan sebagai Unit Baru
                  </button>
                </div>
              )}
            </div>
          )}
        </div>
      )}

      <ScanSearchModal
        open={scanOpen}
        onClose={() => setScanOpen(false)}
        onScanned={handleScanned}
        title="Scan Stiker QR Unit (DEV-...)"
      />
    </div>
  );
}
