import { useState } from "react";
import { Download, FileDown, Palette, Plus, Printer, RefreshCw, ScanLine, Search } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { useAuthStore } from "../stores/authStore";
import { ScanSearchModal } from "./ScanSearchModal";

interface ListToolbarProps {
  newLabel?: string;
  onNew?: () => void;
  onPrint?: () => void;
  onExport?: () => void;
  onExportPdf?: () => void;
  onRefresh?: () => void;
  showDesignButton?: boolean;
  searchValue?: string;
  onSearchChange?: (value: string) => void;
  searchPlaceholder?: string;
}

/** Toolbar standar daftar ala Accurate 5: Baru, Cetak, Simpan (CSV), Desain Faktur, Perbarui. */
export function ListToolbar({
  newLabel = "Baru",
  onNew,
  onPrint,
  onExport,
  onExportPdf,
  onRefresh,
  showDesignButton = false,
  searchValue,
  onSearchChange,
  searchPlaceholder = "Cari nomor / nama...",
}: ListToolbarProps) {
  const navigate = useNavigate();
  const role = useAuthStore((s) => s.user?.role);
  const [scanOpen, setScanOpen] = useState(false);

  return (
    <div className="no-print bg-white rounded-xl border border-slate-200 px-3 py-2.5 flex flex-wrap items-center justify-between gap-2 mb-4">
      <div className="flex flex-wrap items-center gap-1.5">
        {onNew && (
          <button
            type="button"
            onClick={onNew}
            className="rounded-lg bg-brand-600 hover:bg-brand-700 text-white px-3 py-1.5 text-xs font-semibold flex items-center gap-1.5 transition"
          >
            <Plus className="h-3.5 w-3.5" />
            {newLabel}
          </button>
        )}
        {onPrint && (
          <button
            type="button"
            onClick={onPrint}
            className="rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-slate-700 px-3 py-1.5 text-xs font-medium flex items-center gap-1.5 transition"
          >
            <Printer className="h-3.5 w-3.5" />
            Cetak
          </button>
        )}
        {onExport && (
          <button
            type="button"
            onClick={onExport}
            className="rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-slate-700 px-3 py-1.5 text-xs font-medium flex items-center gap-1.5 transition"
          >
            <Download className="h-3.5 w-3.5" />
            Simpan
          </button>
        )}
        {onExportPdf && (
          <button
            type="button"
            onClick={onExportPdf}
            className="rounded-lg border border-emerald-300 bg-emerald-50 hover:bg-emerald-100 text-emerald-800 px-3 py-1.5 text-xs font-semibold flex items-center gap-1.5 transition"
          >
            <FileDown className="h-3.5 w-3.5" />
            PDF
          </button>
        )}
        {showDesignButton && role !== "TEKNISI" && (
          <button
            type="button"
            onClick={() => navigate("/pengaturan/desain-faktur")}
            className="rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-slate-700 px-3 py-1.5 text-xs font-medium flex items-center gap-1.5 transition"
          >
            <Palette className="h-3.5 w-3.5" />
            Desain Faktur
          </button>
        )}
        {onRefresh && (
          <button
            type="button"
            onClick={onRefresh}
            className="rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-slate-700 px-2.5 py-1.5 text-xs font-medium flex items-center gap-1 transition"
            title="Perbarui data"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Perbarui
          </button>
        )}
      </div>

      {onSearchChange !== undefined && (
        <div className="flex items-center gap-1.5 w-full sm:w-auto">
          <div className="relative flex-1 sm:w-64">
            <Search className="h-3.5 w-3.5 text-slate-400 absolute left-2.5 top-2" />
            <input
              value={searchValue ?? ""}
              onChange={(e) => onSearchChange(e.target.value)}
              placeholder={searchPlaceholder}
              className="w-full rounded-lg border border-slate-300 pl-8 pr-3 py-1.5 text-xs focus:border-brand-500 focus:outline-none"
            />
          </div>
          <button
            type="button"
            onClick={() => setScanOpen(true)}
            className="rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-slate-700 px-2.5 py-1.5 text-xs font-medium flex items-center gap-1 shrink-0 transition"
            title="Scan kode barcode / QR"
          >
            <ScanLine className="h-3.5 w-3.5 text-brand-600" />
            <span className="hidden sm:inline">Scan</span>
          </button>
          <ScanSearchModal
            open={scanOpen}
            onClose={() => setScanOpen(false)}
            onScanned={(code) => onSearchChange(code)}
          />
        </div>
      )}
    </div>
  );
}
