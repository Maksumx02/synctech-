import { useCallback, useEffect, useState, type ChangeEvent, type FormEvent } from "react";
import { Bot, Building2, Palette, Printer, RotateCcw, Upload } from "lucide-react";
import { AppShell } from "../components/AppShell";
import { AutoCodeQrField } from "../components/AutoCodeQrField";
import { PrintModal, type PrintPayload } from "../components/PrintModal";
import { SettingTabs } from "../components/SettingTabs";
import { extractApiError } from "../services/apiClient";
import { aiApi, qrApi, usersApi } from "../services/endpoints";
import {
  useAppSettingsStore,
  type ThemeAccent,
  type UiDensity,
  type UiFontScale,
} from "../stores/appSettingsStore";
import { useAuthStore } from "../stores/authStore";
import { useInvoiceTemplateStore } from "../stores/invoiceTemplateStore";
import type { AIStatusResponse, OwnerFinanceQueryResponse, User, UserRole } from "../types/api";
import { ROLE_LABELS } from "../utils/format";

export type PengaturanView = "perusahaan" | "tampilan" | "pengguna" | "ai";

const THEME_OPTIONS: Array<{ id: ThemeAccent; label: string; swatch: string }> = [
  { id: "blue", label: "Biru Accurate", swatch: "bg-[#1558c4]" },
  { id: "emerald", label: "Hijau Zamrud", swatch: "bg-[#059669]" },
  { id: "indigo", label: "Indigo Modern", swatch: "bg-[#4f46e5]" },
  { id: "slate", label: "Abu Elegan", swatch: "bg-[#334155]" },
];

export function PengaturanPage({ view }: { view: PengaturanView }) {
  const currentUser = useAuthStore((s) => s.user);
  const tpl = useInvoiceTemplateStore();
  const appCfg = useAppSettingsStore();

  const [msg, setMsg] = useState<{ kind: "ok" | "err"; text: string } | null>(null);
  const [printPayload, setPrintPayload] = useState<PrintPayload | null>(null);

  const [users, setUsers] = useState<User[]>([]);
  const [aiStatus, setAiStatus] = useState<AIStatusResponse | null>(null);
  const [aiQuestion, setAiQuestion] = useState("");
  const [aiAnswer, setAiAnswer] = useState<OwnerFinanceQueryResponse | null>(null);
  const [aiLoading, setAiLoading] = useState(false);

  const [uCardCode, setUCardCode] = useState("");
  const [uName, setUName] = useState("");
  const [uFull, setUFull] = useState("");
  const [uRole, setURole] = useState<UserRole>("TEKNISI");
  const [uPass, setUPass] = useState("");
  const [uPin, setUPin] = useState("");

  const fetchNextCard = useCallback(async () => {
    try {
      const res = await qrApi.nextCode("user_card");
      setUCardCode(res.code);
    } catch {
      // ignore preview error
    }
  }, []);

  const loadAll = useCallback(async () => {
    if (view !== "pengguna" && view !== "ai") return;
    if (currentUser?.role !== "OWNER") return;
    try {
      const [u, ais] = await Promise.all([
        usersApi.list(),
        aiApi.status().catch(() => null),
      ]);
      setUsers(u);
      setAiStatus(ais);
    } catch (err) {
      setMsg({ kind: "err", text: extractApiError(err) });
    }
  }, [view, currentUser?.role]);

  useEffect(() => {
    void loadAll();
    if (view === "pengguna" && currentUser?.role === "OWNER") void fetchNextCard();
  }, [loadAll, view, currentUser?.role, fetchNextCard]);

  const flashSaved = (text = "Pengaturan otomatis tersimpan.") => {
    setMsg({ kind: "ok", text });
    window.setTimeout(() => setMsg((cur) => (cur?.text === text ? null : cur)), 2000);
  };

  const handleLogoUpload = (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    if (file.size > 300 * 1024) {
      setMsg({ kind: "err", text: "Ukuran logo maksimal 300 KB." });
      return;
    }
    const reader = new FileReader();
    reader.onload = () => {
      tpl.updateTemplate({ companyLogoDataUrl: String(reader.result ?? "") });
      flashSaved("Logo perusahaan berhasil disimpan.");
    };
    reader.readAsDataURL(file);
  };

  const handleCreateUser = async (e: FormEvent) => {
    e.preventDefault();
    setMsg(null);
    try {
      await usersApi.create({
        username: uName,
        full_name: uFull,
        role: uRole,
        password: uPass,
        pin: uPin,
        qr_card_token: uCardCode.trim() || null,
      });
      setUName("");
      setUFull("");
      setUPass("");
      setUPin("");
      void fetchNextCard();
      setMsg({ kind: "ok", text: "Pengguna baru berhasil disimpan beserta kartu login otomatis." });
      await loadAll();
    } catch (err) {
      setMsg({ kind: "err", text: extractApiError(err) });
    }
  };

  const meta = {
    perusahaan: {
      title: "Profil Perusahaan",
      sub: "Identitas usaha, logo, rekening bank, dan QRIS toko untuk seluruh dokumen cetak",
    },
    tampilan: {
      title: "Tampilan Aplikasi",
      sub: "Sesuaikan warna tema, ukuran teks, kerapatan tabel, dan tampilan QR mini di form",
    },
    pengguna: {
      title: "Pengguna & Hak Akses",
      sub: "Kelola akun staf, peran RBAC & kartu login QR",
    },
    ai: {
      title: "Asisten AI Keuangan",
      sub: "Konsol AI lokal (Ollama Node 1)",
    },
  }[view];

  return (
    <AppShell title={meta.title} subtitle={meta.sub}>
      <SettingTabs />
      {msg && (
        <div className={`mb-4 rounded-lg px-4 py-2.5 text-sm border ${msg.kind === "ok" ? "bg-emerald-50 border-emerald-200 text-emerald-800" : "bg-rose-50 border-rose-200 text-rose-700"}`}>
          {msg.text}
        </div>
      )}

      {view === "perusahaan" && (
        <div className="bg-white rounded-xl border border-slate-200 p-6 max-w-3xl space-y-5">
          <div className="flex items-center justify-between border-b border-slate-100 pb-3">
            <div className="flex items-center gap-2">
              <Building2 className="h-5 w-5 text-brand-600" />
              <h2 className="font-semibold text-sm text-slate-900">Identitas Usaha &amp; QRIS Toko</h2>
            </div>
            <button
              type="button"
              onClick={() => {
                tpl.resetTemplate();
                flashSaved("Profil perusahaan dikembalikan ke bawaan.");
              }}
              className="text-xs text-slate-600 hover:text-slate-900 flex items-center gap-1"
            >
              <RotateCcw className="h-3.5 w-3.5" /> Reset
            </button>
          </div>

          <div className="flex flex-wrap items-center gap-4">
            <div className="h-16 w-16 rounded-xl border border-slate-200 bg-slate-50 flex items-center justify-center overflow-hidden shrink-0">
              {tpl.companyLogoDataUrl ? (
                <img src={tpl.companyLogoDataUrl} alt="Logo" className="h-full w-full object-contain" />
              ) : (
                <span className="text-[10px] text-slate-400">LOGO</span>
              )}
            </div>
            <div className="space-y-1">
              <label className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 px-3 py-1.5 text-xs font-medium text-slate-700 cursor-pointer">
                <Upload className="h-3.5 w-3.5" />
                Unggah Logo (maks. 300 KB)
                <input type="file" accept="image/png,image/jpeg,image/webp" onChange={handleLogoUpload} className="hidden" />
              </label>
              {tpl.companyLogoDataUrl && (
                <button
                  type="button"
                  onClick={() => {
                    tpl.updateTemplate({ companyLogoDataUrl: "" });
                    flashSaved("Logo dihapus.");
                  }}
                  className="ml-2 text-xs text-rose-600 hover:underline"
                >
                  Hapus logo
                </button>
              )}
              <p className="text-[11px] text-slate-500">Ditampilkan otomatis di header aplikasi &amp; cetakan faktur.</p>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            <div>
              <label className="block text-xs text-slate-600 mb-1">Nama Perusahaan / Toko</label>
              <input value={tpl.companyName} onChange={(e) => { tpl.updateTemplate({ companyName: e.target.value }); flashSaved(); }} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
            </div>
            <div>
              <label className="block text-xs text-slate-600 mb-1">Subjudul / Bidang Usaha</label>
              <input value={tpl.companyTagline} onChange={(e) => { tpl.updateTemplate({ companyTagline: e.target.value }); flashSaved(); }} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
            </div>
            <div>
              <label className="block text-xs text-slate-600 mb-1">No. Telepon / WhatsApp</label>
              <input value={tpl.companyPhone} onChange={(e) => { tpl.updateTemplate({ companyPhone: e.target.value }); flashSaved(); }} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
            </div>
            <div>
              <label className="block text-xs text-slate-600 mb-1">Email</label>
              <input value={tpl.companyEmail} onChange={(e) => { tpl.updateTemplate({ companyEmail: e.target.value }); flashSaved(); }} placeholder="admin@toko.id" className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
            </div>
            <div>
              <label className="block text-xs text-slate-600 mb-1">Website</label>
              <input value={tpl.companyWebsite} onChange={(e) => { tpl.updateTemplate({ companyWebsite: e.target.value }); flashSaved(); }} placeholder="https://..." className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
            </div>
            <div>
              <label className="block text-xs text-slate-600 mb-1">NPWP (opsional)</label>
              <input value={tpl.companyNpwp} onChange={(e) => { tpl.updateTemplate({ companyNpwp: e.target.value }); flashSaved(); }} placeholder="00.000.000.0-000.000" className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm font-mono" />
            </div>
            <div className="md:col-span-2">
              <label className="block text-xs text-slate-600 mb-1">Alamat Lengkap</label>
              <input value={tpl.companyAddress} onChange={(e) => { tpl.updateTemplate({ companyAddress: e.target.value }); flashSaved(); }} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
            </div>
            <div className="md:col-span-2">
              <label className="block text-xs text-slate-600 mb-1">Info Rekening Bank Pembayaran</label>
              <input value={tpl.companyBankInfo} onChange={(e) => { tpl.updateTemplate({ companyBankInfo: e.target.value }); flashSaved(); }} placeholder="mis. BCA 1234567890 a/n SynchTech Solution" className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
            </div>
          </div>

          <div className="border-t border-slate-100 pt-4 space-y-3">
            <div>
              <label className="block text-xs text-slate-600 mb-1">Label QRIS Toko</label>
              <input value={tpl.qrisLabel} onChange={(e) => { tpl.updateTemplate({ qrisLabel: e.target.value }); flashSaved(); }} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
            </div>
            <AutoCodeQrField
              label="Payload / String QRIS Toko"
              value={tpl.qrisPayload}
              editable
              onChange={(val) => { tpl.updateTemplate({ qrisPayload: val }); flashSaved(); }}
              placeholder="00020101..."
              helper="Otomatis muncul pada Faktur Penjualan & Tanda Terima saat dicetak"
              qrPayload={tpl.qrisPayload.trim() || undefined}
            />
          </div>

          <div>
            <label className="block text-xs text-slate-600 mb-1">Catatan Kaki / Syarat Garansi Default</label>
            <textarea value={tpl.footerNote} onChange={(e) => { tpl.updateTemplate({ footerNote: e.target.value }); flashSaved(); }} rows={2} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs" />
          </div>
        </div>
      )}

      {view === "tampilan" && (
        <div className="bg-white rounded-xl border border-slate-200 p-6 max-w-2xl space-y-5">
          <div className="flex items-center justify-between border-b border-slate-100 pb-3">
            <div className="flex items-center gap-2">
              <Palette className="h-5 w-5 text-brand-600" />
              <h2 className="font-semibold text-sm text-slate-900">Preferensi Tampilan</h2>
            </div>
            <button
              type="button"
              onClick={() => {
                appCfg.resetSettings();
                flashSaved("Tampilan dikembalikan ke default.");
              }}
              className="text-xs text-slate-600 hover:text-slate-900 flex items-center gap-1"
            >
              <RotateCcw className="h-3.5 w-3.5" /> Reset Default
            </button>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-2">Warna Aksen Utama</label>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
              {THEME_OPTIONS.map((t) => (
                <button
                  key={t.id}
                  type="button"
                  onClick={() => { appCfg.updateSettings({ themeAccent: t.id }); flashSaved(); }}
                  className={`rounded-xl border p-3 flex items-center gap-2 text-xs font-semibold transition ${
                    appCfg.themeAccent === t.id
                      ? "border-brand-600 bg-brand-50 text-brand-900"
                      : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
                  }`}
                >
                  <span className={`h-4 w-4 rounded-full shrink-0 ${t.swatch}`} />
                  <span className="truncate">{t.label}</span>
                </button>
              ))}
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-2">Kerapatan Tabel</label>
              <div className="grid grid-cols-2 gap-2">
                {(["comfortable", "compact"] as UiDensity[]).map((d) => (
                  <button
                    key={d}
                    type="button"
                    onClick={() => { appCfg.updateSettings({ density: d }); flashSaved(); }}
                    className={`rounded-lg py-2 text-xs font-semibold border ${
                      appCfg.density === d
                        ? "bg-brand-600 text-white border-brand-600"
                        : "bg-white text-slate-700 border-slate-300"
                    }`}
                  >
                    {d === "comfortable" ? "Nyaman" : "Ringkas"}
                  </button>
                ))}
              </div>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-2">Ukuran Teks</label>
              <div className="grid grid-cols-2 gap-2">
                {(["normal", "large"] as UiFontScale[]).map((f) => (
                  <button
                    key={f}
                    type="button"
                    onClick={() => { appCfg.updateSettings({ fontScale: f }); flashSaved(); }}
                    className={`rounded-lg py-2 text-xs font-semibold border ${
                      appCfg.fontScale === f
                        ? "bg-brand-600 text-white border-brand-600"
                        : "bg-white text-slate-700 border-slate-300"
                    }`}
                  >
                    {f === "normal" ? "Normal" : "Besar"}
                  </button>
                ))}
              </div>
            </div>
          </div>

          <div className="space-y-2.5 border-t border-slate-100 pt-4 text-xs">
            <label className="flex items-center gap-2.5 text-slate-800 cursor-pointer">
              <input
                type="checkbox"
                checked={appCfg.showMiniQrInForms}
                onChange={(e) => { appCfg.updateSettings({ showMiniQrInForms: e.target.checked }); flashSaved(); }}
              />
              Tampilkan QR mini otomatis di dalam form input (Pelanggan, Barang/Jasa, Faktur, Tanda Terima)
            </label>
            <label className="flex items-center gap-2.5 text-slate-800 cursor-pointer">
              <input
                type="checkbox"
                checked={appCfg.sidebarCompact}
                onChange={(e) => { appCfg.updateSettings({ sidebarCompact: e.target.checked }); flashSaved(); }}
              />
              Gunakan sidebar ringkas pada layar desktop
            </label>
          </div>
        </div>
      )}

      {view === "pengguna" && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
          <form onSubmit={handleCreateUser} className="bg-white rounded-xl border border-slate-200 p-5 space-y-3 h-fit">
            <h2 className="font-semibold text-sm">Tambah Pengguna</h2>
            <AutoCodeQrField
              label="ID Kartu Staf (Otomatis)"
              value={uCardCode}
              editable={false}
              helper="Terkunci otomatis — dipakai untuk login kartu + PIN"
            />
            <input required value={uName} onChange={(e) => setUName(e.target.value)} placeholder="Username" className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
            <input required value={uFull} onChange={(e) => setUFull(e.target.value)} placeholder="Nama Lengkap" className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
            <select value={uRole} onChange={(e) => setURole(e.target.value as UserRole)} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm">
              <option value="TEKNISI">Teknisi</option>
              <option value="ADMIN_KASIR">Admin / Kasir</option>
              <option value="SPV">Supervisor (SPV)</option>
              <option value="MANAGER">Manager</option>
              <option value="OWNER">Owner</option>
            </select>
            <input required type="password" minLength={6} value={uPass} onChange={(e) => setUPass(e.target.value)} placeholder="Password (min 6 karakter)" className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
            <input required value={uPin} onChange={(e) => setUPin(e.target.value)} placeholder="PIN 4–6 digit" className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm font-mono" />
            <button type="submit" className="w-full rounded-lg bg-brand-600 text-white py-2.5 text-sm font-semibold">Simpan</button>
          </form>

          <div className="lg:col-span-2 bg-white rounded-xl border border-slate-200 p-4 divide-y divide-slate-100 text-xs">
            {users.map((u) => (
              <div key={u.id} className="py-2.5 flex items-center justify-between gap-2">
                <div>
                  <p className="font-bold">{u.full_name} <span className="font-mono text-slate-500">@{u.username}</span></p>
                  <p className="text-slate-500">{ROLE_LABELS[u.role]} • {u.is_active ? "Aktif" : "Nonaktif"}</p>
                </div>
                <button
                  type="button"
                  onClick={() =>
                    setPrintPayload({
                      kind: "qr-label",
                      title: u.full_name,
                      subtitle: `${ROLE_LABELS[u.role]} (PIN)`,
                      codeText: u.username,
                      qrPath: qrApi.userCardPath(u.id),
                      size: "40x30",
                    })
                  }
                  className="rounded border border-slate-200 px-2.5 py-1.5 hover:bg-slate-50 flex items-center gap-1"
                >
                  <Printer className="h-3.5 w-3.5" /> Cetak Kartu
                </button>
              </div>
            ))}
          </div>
        </div>
      )}

      {view === "ai" && (
        <div className="bg-white rounded-xl border border-slate-200 p-6 space-y-4 max-w-3xl">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Bot className="h-5 w-5 text-brand-600" />
              <h2 className="font-bold text-slate-900">Konsol AI Keuangan (Ollama)</h2>
            </div>
            <span className={`rounded-full px-3 py-1 text-xs font-bold ${aiStatus?.ollama_status === "ONLINE" ? "bg-emerald-100 text-emerald-700" : "bg-amber-100 text-amber-800"}`}>
              Ollama: {aiStatus?.ollama_status ?? "STANDBY"}
            </span>
          </div>
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              setAiLoading(true);
              setMsg(null);
              try {
                setAiAnswer(await aiApi.ownerFinanceQuery(aiQuestion.trim()));
              } catch (err) {
                setMsg({ kind: "err", text: extractApiError(err) });
              } finally {
                setAiLoading(false);
              }
            }}
            className="flex gap-2"
          >
            <input required minLength={3} value={aiQuestion} onChange={(e) => setAiQuestion(e.target.value)} placeholder="Tanya ringkasan laba rugi, arus kas, dll..." className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm" />
            <button type="submit" disabled={aiLoading} className="rounded-lg bg-brand-600 text-white px-4 py-2 text-xs font-semibold">
              {aiLoading ? "Menganalisis..." : "Tanya"}
            </button>
          </form>
          {aiAnswer && (
            <div className="rounded-xl bg-slate-50 border border-slate-200 p-4 space-y-1 text-sm">
              <p className="text-xs font-bold text-brand-700">Status: {aiAnswer.status}</p>
              <p className="whitespace-pre-wrap text-slate-800">{aiAnswer.answer}</p>
            </div>
          )}
        </div>
      )}

      <PrintModal payload={printPayload} onClose={() => setPrintPayload(null)} />
    </AppShell>
  );
}
