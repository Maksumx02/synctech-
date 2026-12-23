import { useEffect, useState } from "react";
import { ScanLine, Search } from "lucide-react";
import { qrApi } from "../services/endpoints";
import type { ItemFull } from "../types/api";
import { formatIDR } from "../utils/format";
import { ScanSearchModal } from "./ScanSearchModal";

interface ItemPickerProps {
  items: ItemFull[];
  value: string;
  onChange: (item: ItemFull | null) => void;
  label?: string;
  placeholder?: string;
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
    <div className="h-12 w-12 shrink-0 rounded border border-slate-200 bg-white flex items-center justify-center overflow-hidden">
      {url ? (
        <img src={url} alt={data} className="h-11 w-11 object-contain" />
      ) : (
        <span className="text-[9px] font-mono text-slate-400">QR</span>
      )}
    </div>
  );
}

/** Pemilih Barang / Jasa dengan pencarian, scan QR barang, dan pratinjau QR mini SKU. */
export function ItemPicker({
  items,
  value,
  onChange,
  label = "Barang / Jasa",
  placeholder = "Cari / scan SKU atau nama barang...",
}: ItemPickerProps) {
  const selected = items.find((i) => i.id === value) ?? null;
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState(false);
  const [scanOpen, setScanOpen] = useState(false);
  const [scanNotFound, setScanNotFound] = useState<string | null>(null);

  const q = query.trim().toLowerCase();
  const matches = items.filter(
    (i) => !q || i.sku.toLowerCase().includes(q) || i.standardized_name.toLowerCase().includes(q)
  );

  const handleScanned = (raw: string) => {
    const k = raw.trim().toLowerCase();
    const hit = items.find((i) => i.sku.toLowerCase() === k || i.standardized_name.toLowerCase() === k);
    if (hit) {
      setScanNotFound(null);
      onChange(hit);
      setQuery("");
      setOpen(false);
    } else {
      setScanNotFound(`Kode "${raw}" tidak cocok dengan barang/jasa yang tersedia.`);
      setQuery(raw);
      setOpen(true);
    }
  };

  return (
    <div className="space-y-1.5">
      <label className="block text-xs font-medium text-slate-700">{label} *</label>

      {selected ? (
        <div className="flex items-center gap-3 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2">
          <MiniQrThumb data={selected.sku} />
          <div className="flex-1 min-w-0">
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="font-mono text-[11px] font-bold text-slate-800">{selected.sku}</span>
              <span className={`rounded-full px-1.5 py-0.5 text-[9px] font-semibold ${
                selected.entity_type === "BARANG_SERVIS"
                  ? "bg-indigo-100 text-indigo-700"
                  : selected.entity_type === "BARANG_OPERASIONAL"
                  ? "bg-amber-100 text-amber-800"
                  : "bg-emerald-100 text-emerald-700"
              }`}>
                {selected.entity_type === "BARANG_SERVIS" ? "JASA" : `Stok: ${selected.stock_available}`}
              </span>
            </div>
            <p className="text-xs font-semibold text-slate-900 truncate">{selected.standardized_name}</p>
            <p className="text-[11px] text-slate-500">{formatIDR(selected.default_sell_price)}</p>
          </div>
          <button
            type="button"
            onClick={() => {
              onChange(null);
              setOpen(true);
            }}
            className="rounded border border-slate-300 bg-white hover:bg-slate-50 px-2.5 py-1 text-[11px] font-medium text-slate-700 shrink-0"
          >
            Ganti
          </button>
        </div>
      ) : (
        <div className="relative">
          <div className="flex gap-1.5">
            <div className="relative flex-1">
              <Search className="h-3.5 w-3.5 text-slate-400 absolute left-2.5 top-2.5" />
              <input
                value={query}
                onFocus={() => setOpen(true)}
                onBlur={() => window.setTimeout(() => setOpen(false), 180)}
                onChange={(e) => {
                  setQuery(e.target.value);
                  setScanNotFound(null);
                  setOpen(true);
                }}
                placeholder={placeholder}
                className="w-full rounded-lg border border-slate-300 pl-8 pr-3 py-2 text-xs focus:border-brand-500 focus:outline-none"
              />
            </div>
            <button
              type="button"
              onClick={() => setScanOpen(true)}
              className="rounded-lg border border-slate-300 bg-white hover:bg-slate-50 px-2.5 py-2 text-xs font-medium text-slate-700 inline-flex items-center gap-1 shrink-0"
              title="Scan QR Barang"
            >
              <ScanLine className="h-3.5 w-3.5 text-brand-600" />
              <span className="hidden sm:inline">Scan</span>
            </button>
          </div>

          {open && (
            <div className="absolute z-30 mt-1 w-full max-h-56 overflow-y-auto rounded-lg border border-slate-200 bg-white shadow-lg divide-y divide-slate-100">
              {matches.slice(0, 25).map((i) => (
                <button
                  key={i.id}
                  type="button"
                  onMouseDown={(e) => {
                    e.preventDefault();
                    onChange(i);
                    setQuery("");
                    setOpen(false);
                  }}
                  className="w-full px-3 py-2 text-left hover:bg-brand-50 flex items-center justify-between gap-2 text-xs"
                >
                  <div className="min-w-0">
                    <p className="font-semibold text-slate-900 truncate">
                      {i.entity_type === "BARANG_SERVIS" ? `[JASA] ${i.standardized_name}` : i.standardized_name}
                    </p>
                    <p className="text-[11px] text-slate-500">
                      <span className="font-mono">{i.sku}</span>
                      {i.entity_type === "BARANG_DAGANG" ? ` • stok ${i.stock_available}` : ""}
                    </p>
                  </div>
                  <span className="font-semibold text-slate-700 shrink-0">{formatIDR(i.default_sell_price)}</span>
                </button>
              ))}
              {matches.length === 0 && (
                <p className="px-3 py-3 text-center text-xs text-slate-500">Tidak ada barang/jasa yang cocok.</p>
              )}
            </div>
          )}
        </div>
      )}

      {scanNotFound && (
        <p className="text-[11px] text-amber-800 bg-amber-50 border border-amber-200 rounded px-2 py-1">
          {scanNotFound}
        </p>
      )}

      <ScanSearchModal
        open={scanOpen}
        onClose={() => setScanOpen(false)}
        onScanned={handleScanned}
        title="Scan QR Barang / Jasa"
      />
    </div>
  );
}
