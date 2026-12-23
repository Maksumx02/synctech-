import { useEffect, useState } from "react";
import { Lock, RefreshCw } from "lucide-react";
import { qrApi } from "../services/endpoints";
import { useAppSettingsStore } from "../stores/appSettingsStore";

interface AutoCodeQrFieldProps {
  label: string;
  value: string;
  onChange?: (value: string) => void;
  onRegenerate?: () => void;
  editable?: boolean;
  placeholder?: string;
  helper?: string;
  qrPayload?: string;
}

/** Kotak ringkas ID / Nomor dokumen otomatis (terkunci read-only secara default) beserta QR mini (52x52px). */
export function AutoCodeQrField({
  label,
  value,
  onChange,
  onRegenerate,
  editable = false,
  placeholder = "Otomatis...",
  helper,
  qrPayload,
}: AutoCodeQrFieldProps) {
  const showMiniQr = useAppSettingsStore((s) => s.showMiniQrInForms);
  const [qrUrl, setQrUrl] = useState<string | null>(null);
  const dataToEncode = (qrPayload ?? value).trim();

  useEffect(() => {
    if (!showMiniQr || !dataToEncode) {
      setQrUrl(null);
      return;
    }
    let active = true;
    let blobUrl: string | null = null;
    const timer = window.setTimeout(() => {
      qrApi
        .fetchPngBlobUrl(qrApi.renderPath(dataToEncode))
        .then((url) => {
          if (!active) {
            URL.revokeObjectURL(url);
            return;
          }
          blobUrl = url;
          setQrUrl(url);
        })
        .catch(() => {
          if (active) setQrUrl(null);
        });
    }, 180);
    return () => {
      active = false;
      window.clearTimeout(timer);
      if (blobUrl) URL.revokeObjectURL(blobUrl);
    };
  }, [dataToEncode, showMiniQr]);

  return (
    <div className="flex items-center gap-3 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2">
      <div className="flex-1 min-w-0">
        <div className="flex items-center justify-between gap-2 mb-0.5">
          <label className="text-[11px] font-medium text-slate-600 truncate flex items-center gap-1">
            {!editable && <Lock className="h-3 w-3 text-slate-400 shrink-0" />}
            <span>{label}</span>
          </label>
          {!editable ? (
            <span className="text-[9px] font-semibold uppercase tracking-wide text-slate-500 bg-slate-200/70 px-1.5 py-0.5 rounded">
              Terkunci
            </span>
          ) : (
            onRegenerate && (
              <button
                type="button"
                onClick={onRegenerate}
                className="text-slate-500 hover:text-brand-600 p-0.5 rounded transition"
                title="Buat ulang"
              >
                <RefreshCw className="h-3 w-3" />
              </button>
            )
          )}
        </div>
        <input
          value={value}
          readOnly={!editable}
          tabIndex={editable ? undefined : -1}
          onChange={(e) => onChange?.(e.target.value)}
          placeholder={placeholder}
          className={`w-full rounded border py-1 font-mono text-xs font-semibold tracking-wide ${
            editable
              ? "border-slate-300 bg-white px-2 text-slate-900 focus:border-brand-500 focus:outline-none"
              : "border-transparent bg-transparent px-0 text-slate-900 select-all cursor-default focus:outline-none"
          }`}
        />
        {helper && <p className="text-[10px] text-slate-500 mt-0.5 truncate">{helper}</p>}
      </div>

      {showMiniQr && (
        <div className="h-[52px] w-[52px] shrink-0 rounded border border-slate-200 bg-white flex items-center justify-center overflow-hidden">
          {qrUrl ? (
            <img src={qrUrl} alt={dataToEncode || label} className="h-12 w-12 object-contain" />
          ) : (
            <span className="text-[9px] text-slate-400 font-mono">QR</span>
          )}
        </div>
      )}
    </div>
  );
}
