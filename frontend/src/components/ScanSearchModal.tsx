import { useEffect, useRef, useState } from "react";
import { Camera, ScanLine, X } from "lucide-react";

interface ScanSearchModalProps {
  open: boolean;
  onClose: () => void;
  onScanned: (value: string) => void;
  title?: string;
}

interface BarcodeDetectorLike {
  detect: (source: ImageBitmapSource) => Promise<Array<{ rawValue: string }>>;
}

type BarcodeDetectorCtor = new (opts?: { formats?: string[] }) => BarcodeDetectorLike;

/** Modal pindai QR/Barcode (scanner USB/Bluetooth + kamera browser bila didukung). */
export function ScanSearchModal({
  open,
  onClose,
  onScanned,
  title = "Scan Kode Dokumen / Barang",
}: ScanSearchModalProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const videoRef = useRef<HTMLVideoElement>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const rafRef = useRef<number | null>(null);

  const [manualCode, setManualCode] = useState("");
  const [cameraActive, setCameraActive] = useState(false);
  const [cameraError, setCameraError] = useState<string | null>(null);

  const stopCamera = () => {
    if (rafRef.current !== null) {
      window.cancelAnimationFrame(rafRef.current);
      rafRef.current = null;
    }
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
    setCameraActive(false);
  };

  useEffect(() => {
    if (!open) {
      stopCamera();
      setManualCode("");
      setCameraError(null);
      return;
    }
    const timer = window.setTimeout(() => inputRef.current?.focus(), 60);
    return () => {
      window.clearTimeout(timer);
      stopCamera();
    };
  }, [open]);

  if (!open) return null;

  const submitValue = (raw: string) => {
    const cleaned = raw.trim();
    if (!cleaned) return;
    stopCamera();
    onScanned(cleaned);
    onClose();
  };

  const startCamera = async () => {
    setCameraError(null);
    const DetectorCtor = (window as unknown as { BarcodeDetector?: BarcodeDetectorCtor }).BarcodeDetector;
    if (!DetectorCtor) {
      setCameraError("Browser ini belum mendukung pemindai kamera langsung. Silakan gunakan scanner USB/Bluetooth atau ketik kode di kolom atas.");
      return;
    }
    if (!navigator.mediaDevices?.getUserMedia) {
      setCameraError("Kamera tidak tersedia pada koneksi ini (butuh HTTPS atau localhost). Gunakan scanner USB/Bluetooth.");
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: "environment" },
      });
      streamRef.current = stream;
      setCameraActive(true);
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
        await videoRef.current.play();
      }
      const detector = new DetectorCtor({ formats: ["qr_code", "code_128", "ean_13", "code_39"] });
      const tick = async () => {
        if (!videoRef.current || !streamRef.current) return;
        try {
          const hits = await detector.detect(videoRef.current);
          if (hits.length > 0 && hits[0].rawValue) {
            submitValue(hits[0].rawValue);
            return;
          }
        } catch {
          // frame belum siap
        }
        rafRef.current = window.requestAnimationFrame(tick);
      };
      rafRef.current = window.requestAnimationFrame(tick);
    } catch {
      setCameraError("Izin kamera ditolak atau perangkat kamera tidak ditemukan.");
      stopCamera();
    }
  };

  return (
    <div className="no-print fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 p-4">
      <div className="bg-white rounded-2xl shadow-xl border border-slate-200 w-full max-w-md overflow-hidden">
        <div className="px-4 py-3 border-b border-slate-200 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <ScanLine className="h-4 w-4 text-brand-600" />
            <h3 className="text-sm font-bold text-slate-900">{title}</h3>
          </div>
          <button
            type="button"
            onClick={() => { stopCamera(); onClose(); }}
            className="text-slate-400 hover:text-slate-700 p-1"
            aria-label="Tutup"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="p-4 space-y-3">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              submitValue(manualCode);
            }}
            className="space-y-2"
          >
            <label className="block text-xs font-medium text-slate-600">
              Arahkan scanner 2D/Barcode USB atau tempel kode:
            </label>
            <div className="flex gap-2">
              <input
                ref={inputRef}
                value={manualCode}
                onChange={(e) => setManualCode(e.target.value)}
                placeholder="Scan kode di sini lalu Enter..."
                className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-brand-500 focus:outline-none"
              />
              <button
                type="submit"
                className="rounded-lg bg-brand-600 hover:bg-brand-700 text-white px-4 py-2 text-xs font-semibold"
              >
                Cari
              </button>
            </div>
          </form>

          <div className="border-t border-slate-100 pt-3 space-y-2">
            {!cameraActive ? (
              <button
                type="button"
                onClick={() => void startCamera()}
                className="w-full rounded-lg border border-slate-300 bg-slate-50 hover:bg-slate-100 text-slate-700 px-3 py-2 text-xs font-medium flex items-center justify-center gap-2 transition"
              >
                <Camera className="h-4 w-4" />
                Gunakan Kamera Perangkat
              </button>
            ) : (
              <div className="space-y-2">
                <video
                  ref={videoRef}
                  playsInline
                  muted
                  className="w-full h-52 object-cover rounded-xl bg-slate-900 border border-slate-200"
                />
                <button
                  type="button"
                  onClick={stopCamera}
                  className="w-full rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-slate-700 px-3 py-1.5 text-xs font-medium"
                >
                  Matikan Kamera
                </button>
              </div>
            )}
            {cameraError && (
              <p className="text-[11px] text-amber-800 bg-amber-50 border border-amber-200 rounded-lg px-2.5 py-2">
                {cameraError}
              </p>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
