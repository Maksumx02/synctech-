import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { AlertTriangle, CheckCircle2, Hand, History, PackagePlus, Play, QrCode, RotateCcw, Timer } from "lucide-react";
import { AppShell } from "../components/AppShell";
import { ScanSearchModal } from "../components/ScanSearchModal";
import { extractApiError } from "../services/apiClient";
import { aiApi, masterApi, ticketsApi } from "../services/endpoints";
import { useAuthStore } from "../stores/authStore";
import type {
  Brand,
  Category,
  CustomerDeviceHistory,
  ItemTechnician,
  PartUsageTechnician,
  TicketTechnician,
} from "../types/api";
import { buildStandardizedPartName, formatDateTime, TICKET_STATUS_META } from "../utils/format";

const BOARD_DAMAGE_OPTIONS = [
  "Mati Total",
  "No Display",
  "Short 19V/3V-5V",
  "Water Damage",
  "Hang/BSOD",
  "No Charging",
  "BIOS/EC Corrupt",
];

const BOARD_ACTION_OPTIONS = [
  "Flash BIOS/EC",
  "Reball/Ganti Chipset",
  "Ganti IC",
  "Jumper Jalur",
  "Ganti Komponen Pasif",
  "Ultrasonic Cleaning",
];

export function TeknisiPage() {
  const user = useAuthStore((s) => s.user);
  const [pool, setPool] = useState<TicketTechnician[]>([]);
  const [myTickets, setMyTickets] = useState<TicketTechnician[]>([]);
  const [selected, setSelected] = useState<TicketTechnician | null>(null);
  const [usages, setUsages] = useState<PartUsageTechnician[]>([]);
  const [brands, setBrands] = useState<Brand[]>([]);
  const [categories, setCategories] = useState<Category[]>([]);
  const [items, setItems] = useState<ItemTechnician[]>([]);
  const [msg, setMsg] = useState<{ kind: "ok" | "err"; text: string } | null>(null);
  const [tickNow, setTickNow] = useState(() => Date.now());

  // Diagnosa form (SOP deterministik 3 kolom wajib)
  const [diagDamage, setDiagDamage] = useState("");
  const [diagAction, setDiagAction] = useState("");
  const [diagIc, setDiagIc] = useState("");
  const [diagNotes, setDiagNotes] = useState("");

  // Request Part form (Parameter terkunci dipilih di sini)
  const [reqCategoryId, setReqCategoryId] = useState("");
  const [reqBrandId, setReqBrandId] = useState("");
  const [reqSpec, setReqSpec] = useState("");
  const [reqLockedParams, setReqLockedParams] = useState<Record<string, string>>({});
  const [reqQty, setReqQty] = useState(1);

  // Reserve part form
  const [reserveQr, setReserveQr] = useState("");
  const [reserveItemId, setReserveItemId] = useState("");

  // Interupsi selesai modal
  const [showInterrupt, setShowInterrupt] = useState(false);
  const [interruptReason, setInterruptReason] = useState("");
  const [aiDiagReply, setAiDiagReply] = useState<string | null>(null);
  const [aiBusy, setAiBusy] = useState(false);

  // Scan QR unit cepat & riwayat perangkat persisten
  const [unitScanInput, setUnitScanInput] = useState("");
  const [showUnitScanModal, setShowUnitScanModal] = useState(false);
  const [deviceHistory, setDeviceHistory] = useState<CustomerDeviceHistory | null>(null);

  const loadAll = useCallback(async () => {
    try {
      const [p, allT, b, c, it] = await Promise.all([
        ticketsApi.listPool(),
        ticketsApi.list(),
        masterApi.listBrands(),
        masterApi.listCategories(),
        masterApi.listItems(),
      ]);
      setPool(p);
      const mine = user ? allT.filter((t) => t.technician_id === user.id || user.role !== "TEKNISI") : allT;
      setMyTickets(mine);
      setBrands(b);
      setCategories(c);
      setItems(it);
      if (selected) {
        const refreshed = allT.find((t) => t.id === selected.id) ?? null;
        setSelected(refreshed);
      }
    } catch (err) {
      setMsg({ kind: "err", text: extractApiError(err) });
    }
  }, [selected?.id, user]);

  useEffect(() => {
    void loadAll();
  }, [user?.id]);

  useEffect(() => {
    const id = window.setInterval(() => setTickNow(Date.now()), 1000);
    return () => window.clearInterval(id);
  }, []);

  useEffect(() => {
    if (!selected) {
      setUsages([]);
      setDeviceHistory(null);
      return;
    }
    setDiagDamage(selected.diagnosis_damage ?? "");
    setDiagAction(selected.diagnosis_action ?? "");
    setDiagIc(selected.diagnosis_ic_location ?? "");
    setDiagNotes(selected.diagnosis_notes ?? "");
    ticketsApi
      .listPartUsages(selected.id)
      .then(setUsages)
      .catch(() => setUsages([]));
    if (selected.device_id) {
      masterApi
        .getDeviceHistory(selected.device_id)
        .then(setDeviceHistory)
        .catch(() => setDeviceHistory(null));
    } else {
      setDeviceHistory(null);
    }
  }, [selected?.id, selected?.device_id]);

  const handleFindTicketByScan = (rawCode: string) => {
    const code = rawCode.trim().toLowerCase();
    if (!code) return;
    const all = [...myTickets, ...pool];
    const found = all.find(
      (t) =>
        t.unit_qr_code.toLowerCase() === code ||
        t.ticket_number.toLowerCase() === code ||
        (t.device_code ?? "").toLowerCase() === code
    );
    if (found) {
      setSelected(found);
      setUnitScanInput("");
      setMsg({ kind: "ok", text: `Unit ditemukan: ${found.ticket_number} (${found.device_model}).` });
    } else {
      setMsg({ kind: "err", text: `Kode '${rawCode}' tidak ditemukan pada antrean atau tiket Anda.` });
    }
  };

  const toggleBoardAction = (actionLabel: string) => {
    const parts = diagAction
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    const exists = parts.some((p) => p.toLowerCase() === actionLabel.toLowerCase());
    const next = exists
      ? parts.filter((p) => p.toLowerCase() !== actionLabel.toLowerCase())
      : [...parts, actionLabel];
    setDiagAction(next.join(", "));
  };

  const activeCategory = categories.find((c) => c.id === reqCategoryId);
  const activeBrand = brands.find((b) => b.id === reqBrandId);
  const previewName = useMemo(() => {
    if (!activeCategory) return "";
    return buildStandardizedPartName({
      categoryName: activeCategory.name,
      brandName: activeBrand?.name,
      seriesSpec: reqSpec,
      lockedParams: reqLockedParams,
      paramDefs: activeCategory.parameter_definitions,
    });
  }, [activeCategory, activeBrand, reqSpec, reqLockedParams]);

  const handleClaim = async (ticketId: string) => {
    setMsg(null);
    try {
      const t = await ticketsApi.claim(ticketId);
      setSelected(t);
      setMsg({ kind: "ok", text: `Tiket ${t.ticket_number} berhasil diklaim ke akun Anda.` });
      await loadAll();
    } catch (err) {
      setMsg({ kind: "err", text: extractApiError(err) });
    }
  };

  const handleSaveDiagnosis = async (e: FormEvent) => {
    e.preventDefault();
    if (!selected) return;
    setMsg(null);
    try {
      const t = await ticketsApi.diagnose(selected.id, {
        diagnosis_damage: diagDamage,
        diagnosis_action: diagAction,
        diagnosis_ic_location: diagIc,
        diagnosis_notes: diagNotes || undefined,
      });
      setSelected(t);
      setMsg({ kind: "ok", text: "Parameter diagnosa motherboard tersimpan." });
      await loadAll();
    } catch (err) {
      setMsg({ kind: "err", text: extractApiError(err) });
    }
  };

  const handleRequestPart = async (e: FormEvent) => {
    e.preventDefault();
    if (!selected || !reqCategoryId) return;
    setMsg(null);
    try {
      const req = await ticketsApi.requestPart(selected.id, {
        category_id: reqCategoryId,
        brand_id: reqBrandId || null,
        series_spec: reqSpec,
        locked_params: reqLockedParams,
        quantity: reqQty,
      });
      setMsg({ kind: "ok", text: `Request part terkirim: ${req.standardized_part_name}` });
      setReqSpec("");
      setReqLockedParams({});
      await loadAll();
    } catch (err) {
      setMsg({ kind: "err", text: extractApiError(err) });
    }
  };

  const handleReserve = async (e: FormEvent) => {
    e.preventDefault();
    if (!selected) return;
    setMsg(null);
    try {
      await ticketsApi.reservePart(selected.id, {
        qr_code: reserveQr.trim() || undefined,
        item_id: !reserveQr.trim() && reserveItemId ? reserveItemId : undefined,
        quantity: 1,
      });
      setReserveQr("");
      setReserveItemId("");
      setMsg({ kind: "ok", text: "Part berhasil di-reserve ke tiket." });
      setUsages(await ticketsApi.listPartUsages(selected.id));
      await loadAll();
    } catch (err) {
      setMsg({ kind: "err", text: extractApiError(err) });
    }
  };

  const handleUnreserve = async (usageId: string) => {
    if (!selected) return;
    const reason = window.prompt("Alasan Batal Pasang (wajib diisi):");
    if (!reason || reason.trim().length < 3) return;
    setMsg(null);
    try {
      await ticketsApi.unreservePart(usageId, reason.trim());
      setMsg({ kind: "ok", text: "Part dikembalikan ke stok gudang (available)." });
      setUsages(await ticketsApi.listPartUsages(selected.id));
      await loadAll();
    } catch (err) {
      setMsg({ kind: "err", text: extractApiError(err) });
    }
  };

  const handleStartTest = async () => {
    if (!selected) return;
    setMsg(null);
    try {
      const t = await ticketsApi.startRunningTest(selected.id);
      setSelected(t);
      setMsg({ kind: "ok", text: "Running Test dimulai." });
      await loadAll();
    } catch (err) {
      setMsg({ kind: "err", text: extractApiError(err) });
    }
  };

  const handleFinishNormal = async () => {
    if (!selected) return;
    setMsg(null);
    try {
      const t = await ticketsApi.finish(selected.id, { is_interrupted: false });
      setSelected(t);
      setMsg({ kind: "ok", text: "Unit lolos QC & siap diambil di kasir." });
      await loadAll();
    } catch (err) {
      setMsg({ kind: "err", text: extractApiError(err) });
    }
  };

  const handleInterruptSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!selected) return;
    setMsg(null);
    try {
      const t = await ticketsApi.finish(selected.id, {
        is_interrupted: true,
        interruption_reason: interruptReason,
      });
      setSelected(t);
      setShowInterrupt(false);
      setInterruptReason("");
      setMsg({ kind: "ok", text: "Interupsi Selesai dicatat pada Audit Log & siap dicetak di Faktur." });
      await loadAll();
    } catch (err) {
      setMsg({ kind: "err", text: extractApiError(err) });
    }
  };

  const runningElapsed = useMemo(() => {
    if (!selected?.running_test_started_at || selected.status !== "RUNNING_TEST") return null;
    const start = new Date(selected.running_test_started_at).getTime();
    const secs = Math.max(0, Math.floor((tickNow - start) / 1000));
    const h = String(Math.floor(secs / 3600)).padStart(2, "0");
    const m = String(Math.floor((secs % 3600) / 60)).padStart(2, "0");
    const s = String(secs % 60).padStart(2, "0");
    return `${h}:${m}:${s}`;
  }, [selected, tickNow]);

  const handleAskDiagAi = async () => {
    if (!selected) return;
    setAiBusy(true);
    setAiDiagReply(null);
    try {
      const b = brands.find((x) => x.id === selected.brand_id);
      const res = await aiApi.diagnosisAssist({
        brand: b?.name ?? "",
        device_model: selected.device_model,
        symptoms: diagDamage || selected.initial_complaint,
        ic_code: diagIc || undefined,
      });
      setAiDiagReply(res.response_text);
    } catch (err) {
      setMsg({ kind: "err", text: extractApiError(err) });
    } finally {
      setAiBusy(false);
    }
  };

  const sparepartCategories = categories.filter((c) => c.entity_type === "BARANG_DAGANG");
  const stockItems = items.filter((i) => i.entity_type === "BARANG_DAGANG" && i.stock_available > 0);

  return (
    <AppShell
      title="Workspace Teknisi"
      subtitle="Bursa Tiket, Lembar Kerja Board-Level, Request Part & Timer Running Test"
    >
      {msg && (
        <div
          className={`mb-4 rounded-lg px-4 py-2.5 text-sm border ${
            msg.kind === "ok"
              ? "bg-emerald-50 border-emerald-200 text-emerald-800"
              : "bg-rose-50 border-rose-200 text-rose-700"
          }`}
        >
          {msg.text}
        </div>
      )}

      {/* Bar Scan QR Unit Cepat */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          handleFindTicketByScan(unitScanInput);
        }}
        className="mb-4 bg-white rounded-xl border border-slate-200 px-3 py-2.5 flex flex-wrap items-center gap-2"
      >
        <QrCode className="h-4 w-4 text-brand-600 shrink-0" />
        <input
          value={unitScanInput}
          onChange={(e) => setUnitScanInput(e.target.value)}
          placeholder="Scan QR Unit / ketik No. Tanda Terima atau DEV-... lalu Enter"
          className="flex-1 min-w-[220px] rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-mono"
        />
        <button
          type="submit"
          className="rounded-lg bg-slate-800 hover:bg-slate-900 text-white px-3 py-1.5 text-xs font-semibold"
        >
          Buka Unit
        </button>
        <button
          type="button"
          onClick={() => setShowUnitScanModal(true)}
          className="rounded-lg border border-brand-300 bg-brand-50 hover:bg-brand-100 text-brand-800 px-3 py-1.5 text-xs font-semibold flex items-center gap-1"
        >
          <QrCode className="h-3.5 w-3.5" /> Scan Kamera
        </button>
      </form>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        {/* Kolom Kiri: Bursa Tiket & Tiket Saya */}
        <div className="space-y-4">
          <section className="bg-white rounded-xl border border-slate-200 p-4">
            <h2 className="font-semibold text-sm text-slate-900 mb-3">
              Bursa Tiket Terbuka ({pool.length})
            </h2>
            {pool.length === 0 ? (
              <p className="text-xs text-slate-400">Tidak ada antrean baru di bursa.</p>
            ) : (
              <div className="space-y-2">
                {pool.map((t) => (
                  <div key={t.id} className="rounded-lg border border-slate-200 p-3 space-y-2">
                    <div>
                      <p className="text-xs font-mono font-bold text-slate-800">{t.ticket_number}</p>
                      <p className="text-sm font-semibold">{t.device_model}</p>
                      <p className="text-xs text-slate-500">{t.initial_complaint}</p>
                    </div>
                    <button
                      type="button"
                      onClick={() => void handleClaim(t.id)}
                      className="w-full rounded-lg bg-brand-600 hover:bg-brand-700 text-white py-1.5 text-xs font-semibold flex items-center justify-center gap-1.5"
                    >
                      <Hand className="h-3.5 w-3.5" />
                      Ambil Tiket (Self-Assign)
                    </button>
                  </div>
                ))}
              </div>
            )}
          </section>

          <section className="bg-white rounded-xl border border-slate-200 p-4">
            <h2 className="font-semibold text-sm text-slate-900 mb-3">
              Tiket Aktif Saya ({myTickets.length})
            </h2>
            <div className="space-y-2 max-h-96 overflow-y-auto">
              {myTickets.map((t) => {
                const meta = TICKET_STATUS_META[t.status];
                return (
                  <button
                    key={t.id}
                    type="button"
                    onClick={() => setSelected(t)}
                    className={`w-full text-left rounded-lg border p-3 transition ${
                      selected?.id === t.id
                        ? "border-brand-500 bg-brand-50"
                        : "border-slate-200 hover:bg-slate-50"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-mono font-bold">{t.ticket_number}</span>
                      <span className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${meta.badgeClass}`}>
                        {meta.label}
                      </span>
                    </div>
                    <p className="text-sm font-medium mt-1">{t.device_model}</p>
                  </button>
                );
              })}
            </div>
          </section>
        </div>

        {/* Kolom Kanan: Lembar Kerja Board-Level */}
        <div className="lg:col-span-2 space-y-4">
          {!selected ? (
            <div className="bg-white rounded-xl border border-dashed border-slate-300 p-10 text-center text-sm text-slate-500">
              Pilih tiket dari daftar atau ambil tiket baru dari Bursa Tiket untuk mulai bekerja.
            </div>
          ) : (
            <>
              <div className="bg-white rounded-xl border border-slate-200 p-5 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-3">
                  <div>
                    <p className="font-mono text-xs text-slate-500">
                      {selected.ticket_number} • QR Unit: {selected.unit_qr_code}
                    </p>
                    <h2 className="text-lg font-bold text-slate-900">{selected.device_model}</h2>
                    <p className="text-xs text-slate-600">{selected.initial_complaint}</p>
                  </div>
                  <span
                    className={`rounded-full px-3 py-1 text-xs font-bold ${
                      TICKET_STATUS_META[selected.status].badgeClass
                    }`}
                  >
                    {TICKET_STATUS_META[selected.status].label}
                  </span>
                </div>

                {runningElapsed && (
                  <div className="rounded-xl bg-purple-50 border border-purple-200 p-4 flex items-center justify-between">
                    <div className="flex items-center gap-2 text-purple-800">
                      <Timer className="h-5 w-5" />
                      <span className="font-semibold text-sm">Running Test Berjalan</span>
                    </div>
                    <span className="font-mono text-2xl font-bold text-purple-900">{runningElapsed}</span>
                  </div>
                )}

                {/* Riwayat Servis Sebelumnya (Unit Persisten DEV-...) */}
                {deviceHistory && deviceHistory.tickets.length > 1 && (
                  <div className="rounded-xl bg-sky-50 border border-sky-200 p-3 space-y-1.5 text-xs">
                    <p className="font-semibold text-sky-900 flex items-center gap-1.5">
                      <History className="h-3.5 w-3.5" />
                      Riwayat Servis Sebelumnya — {deviceHistory.device.device_code} ({deviceHistory.tickets.length - 1} kunjungan lalu)
                    </p>
                    <div className="space-y-1 max-h-28 overflow-y-auto">
                      {deviceHistory.tickets
                        .filter((h) => h.id !== selected.id)
                        .slice(0, 5)
                        .map((h) => (
                          <div key={h.id} className="bg-white/80 rounded px-2.5 py-1.5 border border-sky-100">
                            <div className="flex justify-between gap-2">
                              <span className="font-mono font-semibold text-slate-800">{h.ticket_number}</span>
                              <span className="text-[10px] text-slate-500">{formatDateTime(h.created_at)}</span>
                            </div>
                            <p className="text-slate-700">
                              {h.diagnosis_damage ? `${h.diagnosis_damage} • ` : ""}
                              {h.diagnosis_action || h.initial_complaint}
                              {h.diagnosis_ic_location ? ` (${h.diagnosis_ic_location})` : ""}
                            </p>
                          </div>
                        ))}
                    </div>
                  </div>
                )}

                {/* Form Diagnosa Wajib (SOP Gatekeeper) */}
                <form onSubmit={handleSaveDiagnosis} className="space-y-3">
                  <h3 className="text-sm font-semibold text-slate-900">
                    Parameter Diagnosa Board-Level (Wajib sebelum Running Test)
                  </h3>
                  <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                    <select
                      value={BOARD_DAMAGE_OPTIONS.includes(diagDamage) ? diagDamage : ""}
                      onChange={(e) => {
                        if (e.target.value) setDiagDamage(e.target.value);
                      }}
                      className="rounded-lg border border-slate-300 px-3 py-2 text-xs bg-slate-50"
                    >
                      <option value="">Pilih Kerusakan Baku...</option>
                      {BOARD_DAMAGE_OPTIONS.map((opt) => (
                        <option key={opt} value={opt}>
                          {opt}
                        </option>
                      ))}
                    </select>
                    <input
                      required
                      value={diagDamage}
                      onChange={(e) => setDiagDamage(e.target.value)}
                      placeholder="Kerusakan (wajib, bisa edit manual)"
                      className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                    />
                    <input
                      required
                      value={diagIc}
                      onChange={(e) => setDiagIc(e.target.value)}
                      placeholder="Kode Lokasi IC (mis. PU401 / KBC1)"
                      className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                    />
                  </div>
                  <div className="space-y-1.5">
                    <p className="text-[11px] font-medium text-slate-500">Checklist Tindakan Baku (klik untuk tambah/hapus):</p>
                    <div className="flex flex-wrap gap-1.5">
                      {BOARD_ACTION_OPTIONS.map((opt) => {
                        const active = diagAction
                          .split(",")
                          .map((s) => s.trim().toLowerCase())
                          .includes(opt.toLowerCase());
                        return (
                          <button
                            key={opt}
                            type="button"
                            onClick={() => toggleBoardAction(opt)}
                            className={`rounded-full px-2.5 py-1 text-[11px] font-medium border transition ${
                              active
                                ? "bg-brand-600 text-white border-brand-600"
                                : "bg-white text-slate-700 border-slate-300 hover:bg-slate-50"
                            }`}
                          >
                            {active ? "✓ " : "+ "}{opt}
                          </button>
                        );
                      })}
                    </div>
                  </div>
                  <input
                    required
                    value={diagAction}
                    onChange={(e) => setDiagAction(e.target.value)}
                    placeholder="Tindakan perbaikan (wajib)"
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                  <textarea
                    value={diagNotes}
                    onChange={(e) => setDiagNotes(e.target.value)}
                    placeholder="Catatan tambahan teknisi (opsional)"
                    rows={2}
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                  <div className="flex flex-wrap gap-2">
                    <button
                      type="submit"
                      className="rounded-lg bg-slate-800 hover:bg-slate-900 text-white px-4 py-2 text-xs font-semibold"
                    >
                      Simpan Diagnosa
                    </button>
                    <button
                      type="button"
                      onClick={() => void handleStartTest()}
                      className="rounded-lg bg-purple-600 hover:bg-purple-700 text-white px-4 py-2 text-xs font-semibold flex items-center gap-1.5"
                    >
                      <Play className="h-3.5 w-3.5" />
                      Mulai Running Test
                    </button>
                    <button
                      type="button"
                      onClick={() => void handleFinishNormal()}
                      className="rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white px-4 py-2 text-xs font-semibold flex items-center gap-1.5"
                    >
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      Lolos QC / Selesai
                    </button>
                    <button
                      type="button"
                      onClick={() => setShowInterrupt(true)}
                      className="rounded-lg bg-amber-600 hover:bg-amber-700 text-white px-4 py-2 text-xs font-semibold flex items-center gap-1.5"
                    >
                      <AlertTriangle className="h-3.5 w-3.5" />
                      Interupsi Selesai
                    </button>
                    <button
                      type="button"
                      disabled={aiBusy}
                      onClick={() => void handleAskDiagAi()}
                      className="rounded-lg bg-indigo-600 hover:bg-indigo-700 disabled:opacity-60 text-white px-4 py-2 text-xs font-semibold"
                    >
                      {aiBusy ? "AI..." : "Asisten Diagnosa AI"}
                    </button>
                  </div>
                  {aiDiagReply && (
                    <div className="rounded-lg bg-indigo-50 border border-indigo-200 p-3 text-xs text-indigo-900 whitespace-pre-wrap">
                      {aiDiagReply}
                    </div>
                  )}
                </form>
              </div>

              {/* Request Part dengan Parameter Terkunci */}
              <form
                onSubmit={handleRequestPart}
                className="bg-white rounded-xl border border-slate-200 p-5 space-y-3"
              >
                <h3 className="text-sm font-semibold text-slate-900 flex items-center gap-2">
                  <PackagePlus className="h-4 w-4 text-brand-600" />
                  Ajukan Request Part (Parameter Terkunci)
                </h3>
                <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                  <select
                    required
                    value={reqCategoryId}
                    onChange={(e) => {
                      setReqCategoryId(e.target.value);
                      setReqLockedParams({});
                    }}
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  >
                    <option value="">Pilih Kategori...</option>
                    {sparepartCategories.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.name}
                      </option>
                    ))}
                  </select>
                  <select
                    value={reqBrandId}
                    onChange={(e) => setReqBrandId(e.target.value)}
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  >
                    <option value="">Pilih Merk...</option>
                    {brands.map((b) => (
                      <option key={b.id} value={b.id}>
                        {b.name}
                      </option>
                    ))}
                  </select>
                  <input
                    required
                    value={reqSpec}
                    onChange={(e) => setReqSpec(e.target.value)}
                    placeholder="Seri / Spek (mis. X441 Tanam)"
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                {activeCategory && activeCategory.parameter_definitions.length > 0 && (
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                    {activeCategory.parameter_definitions.map((def) => (
                      <div key={def.id}>
                        <label className="block text-xs font-medium text-slate-600 mb-1">
                          {def.param_name} {def.is_required ? "*" : ""}
                        </label>
                        <select
                          required={def.is_required}
                          value={reqLockedParams[def.param_name] ?? ""}
                          onChange={(e) =>
                            setReqLockedParams((prev) => ({
                              ...prev,
                              [def.param_name]: e.target.value,
                            }))
                          }
                          className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                        >
                          <option value="">Pilih {def.param_name}...</option>
                          {def.allowed_values.map((val) => (
                            <option key={val} value={val}>
                              {val}
                            </option>
                          ))}
                        </select>
                      </div>
                    ))}
                  </div>
                )}
                {previewName && (
                  <div className="rounded-lg bg-brand-50 border border-brand-100 px-3 py-2 text-xs text-brand-900">
                    Nama Otomatis Baku: <span className="font-bold">{previewName}</span>
                  </div>
                )}
                <div className="flex items-center gap-3">
                  <input
                    type="number"
                    min={1}
                    value={reqQty}
                    onChange={(e) => setReqQty(Math.max(1, Number(e.target.value)))}
                    className="w-24 rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                  <button
                    type="submit"
                    className="rounded-lg bg-brand-600 hover:bg-brand-700 text-white px-4 py-2 text-xs font-semibold"
                  >
                    Kirim Request Part ke Kasir/SPV
                  </button>
                </div>
              </form>

              {/* Reserve & Unreserve Part */}
              <div className="bg-white rounded-xl border border-slate-200 p-5 space-y-3">
                <h3 className="text-sm font-semibold text-slate-900">Pasang / Reserve &amp; Batal Pasang Part</h3>
                <form onSubmit={handleReserve} className="grid grid-cols-1 md:grid-cols-3 gap-2">
                  <input
                    value={reserveQr}
                    onChange={(e) => setReserveQr(e.target.value)}
                    placeholder="Scan QR Part (PART-...)"
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm font-mono"
                  />
                  <select
                    value={reserveItemId}
                    onChange={(e) => setReserveItemId(e.target.value)}
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  >
                    <option value="">Atau pilih stok available...</option>
                    {stockItems.map((i) => (
                      <option key={i.id} value={i.id}>
                        {i.standardized_name} (sisa {i.stock_available})
                      </option>
                    ))}
                  </select>
                  <button
                    type="submit"
                    className="rounded-lg bg-sky-600 hover:bg-sky-700 text-white px-4 py-2 text-xs font-semibold"
                  >
                    Reserve ke Unit
                  </button>
                </form>

                {usages.length > 0 && (
                  <div className="divide-y divide-slate-100 text-xs">
                    {usages.map((u) => {
                      const item = items.find((i) => i.id === u.item_id);
                      return (
                        <div key={u.id} className="py-2 flex items-center justify-between gap-2">
                          <div>
                            <p className="font-medium text-slate-800">
                              {item?.standardized_name ?? u.item_id} × {u.quantity}
                            </p>
                            <p className="text-slate-500">Status: {u.usage_status}</p>
                          </div>
                          {(u.usage_status === "RESERVED" || u.usage_status === "INSTALLED") && (
                            <button
                              type="button"
                              onClick={() => void handleUnreserve(u.id)}
                              className="rounded-lg border border-amber-300 text-amber-800 hover:bg-amber-50 px-2.5 py-1 flex items-center gap-1"
                            >
                              <RotateCcw className="h-3 w-3" />
                              Batal Pasang
                            </button>
                          )}
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>
            </>
          )}
        </div>
      </div>

      {/* Modal Interupsi Selesai */}
      {showInterrupt && (
        <div className="fixed inset-0 z-50 bg-slate-900/50 flex items-center justify-center p-4">
          <form
            onSubmit={handleInterruptSubmit}
            className="bg-white rounded-xl shadow-xl max-w-md w-full p-5 space-y-3"
          >
            <h3 className="font-bold text-slate-900">Interupsi Selesai (Customer Urgent)</h3>
            <p className="text-xs text-slate-600">
              Alasan ini wajib diisi, tercatat permanen di Audit Log, dan akan ikut tercetak pada Faktur Jual.
            </p>
            <textarea
              required
              minLength={3}
              value={interruptReason}
              onChange={(e) => setInterruptReason(e.target.value)}
              rows={3}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              placeholder="Contoh: Pelanggan mendesak membawa unit sebelum uji ketahanan selesai..."
            />
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setShowInterrupt(false)}
                className="rounded-lg border border-slate-300 px-3 py-2 text-xs font-medium"
              >
                Batal
              </button>
              <button
                type="submit"
                className="rounded-lg bg-amber-600 hover:bg-amber-700 text-white px-4 py-2 text-xs font-semibold"
              >
                Simpan Interupsi
              </button>
            </div>
          </form>
        </div>
      )}
      <ScanSearchModal
        open={showUnitScanModal}
        title="Scan QR Unit / Stiker Perangkat"
        onClose={() => setShowUnitScanModal(false)}
        onScanned={(val) => {
          setShowUnitScanModal(false);
          handleFindTicketByScan(val);
        }}
      />
    </AppShell>
  );
}
