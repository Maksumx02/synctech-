import { useEffect, useState, type FormEvent } from "react";
import { Plus, Printer, ScanLine, Search, UserCheck, X } from "lucide-react";
import { extractApiError } from "../services/apiClient";
import { masterApi, qrApi } from "../services/endpoints";
import type { Contact } from "../types/api";
import { AutoCodeQrField } from "./AutoCodeQrField";
import { ScanSearchModal } from "./ScanSearchModal";

interface ContactPickerProps {
  role: "customer" | "supplier";
  contacts: Contact[];
  value: string;
  onChange: (contact: Contact | null) => void;
  onContactCreated: (created: Contact) => void;
  onPrintQr?: (contact: Contact) => void;
  label?: string;
  required?: boolean;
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

/** Pemilih Pelanggan / Pemasok dengan cari, scan QR, pratinjau QR mini, + Baru, dan Ambil dari Peran Sebaliknya. */
export function ContactPicker({
  role,
  contacts,
  value,
  onChange,
  onContactCreated,
  onPrintQr,
  label,
  required = false,
}: ContactPickerProps) {
  const isCust = role === "customer";
  const idKey = isCust ? "customer_id" : "supplier_id";
  const codeKey = isCust ? "customer_code" : "supplier_code";
  const roleLabel = isCust ? "Pelanggan" : "Pemasok";
  const otherLabel = isCust ? "Pemasok" : "Pelanggan";

  const selected = contacts.find((c) => c[idKey] === value) ?? null;

  const [query, setQuery] = useState("");
  const [dropdownOpen, setDropdownOpen] = useState(false);
  const [scanOpen, setScanOpen] = useState(false);
  const [addOpen, setAddOpen] = useState(false);
  const [addTab, setAddTab] = useState<"new" | "promote">("new");
  const [scanNotFound, setScanNotFound] = useState<string | null>(null);

  // Quick-add / promote state
  const [newCode, setNewCode] = useState("");
  const [newName, setNewName] = useState("");
  const [newPhone, setNewPhone] = useState("");
  const [newAddress, setNewAddress] = useState("");
  const [newBank, setNewBank] = useState("");
  const [newQris, setNewQris] = useState("");
  const [newCorp, setNewCorp] = useState(false);
  const [newLimit, setNewLimit] = useState("0");
  const [saving, setSaving] = useState(false);
  const [errMsg, setErrMsg] = useState<string | null>(null);

  // Promote existing contact state
  const [promoteCandidates, setPromoteCandidates] = useState<Contact[]>([]);
  const [promoteSearch, setPromoteSearch] = useState("");
  const [promoteChosen, setPromoteChosen] = useState<Contact | null>(null);

  const openQuickAdd = () => {
    setErrMsg(null);
    setAddTab("new");
    setNewName("");
    setNewPhone("");
    setNewAddress("");
    setNewBank("");
    setNewQris("");
    setNewCorp(false);
    setNewLimit("0");
    setPromoteChosen(null);
    setPromoteSearch("");
    setAddOpen(true);
    void qrApi
      .nextCode(isCust ? "customer" : "supplier")
      .then((r) => setNewCode(r.code))
      .catch(() => setNewCode(""));
    void masterApi
      .listContacts()
      .then((all) => {
        setPromoteCandidates(
          all.filter((c) => (isCust ? c.is_supplier && !c.is_customer : c.is_customer && !c.is_supplier))
        );
      })
      .catch(() => setPromoteCandidates([]));
  };

  const handleQuickCreate = async (e: FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setErrMsg(null);
    try {
      const created = await masterApi.createContact({
        customer_code: isCust && newCode ? newCode : null,
        supplier_code: !isCust && newCode ? newCode : null,
        full_name: newName,
        phone: newPhone,
        address: newAddress || undefined,
        bank_account: !isCust ? newBank || undefined : undefined,
        qris_payload: newQris.trim() || null,
        is_customer: isCust,
        is_supplier: !isCust,
        is_corporate: isCust ? newCorp : false,
        credit_limit: isCust && newCorp ? newLimit : "0",
      });
      onContactCreated(created);
      onChange(created);
      setAddOpen(false);
      setQuery("");
    } catch (err) {
      setErrMsg(extractApiError(err));
    } finally {
      setSaving(false);
    }
  };

  const handlePromote = async (e: FormEvent) => {
    e.preventDefault();
    if (!promoteChosen) {
      setErrMsg(`Pilih ${otherLabel.toLowerCase()} terlebih dahulu.`);
      return;
    }
    setSaving(true);
    setErrMsg(null);
    try {
      const updated = await masterApi.updateContact(promoteChosen.contact_key, {
        is_customer: isCust ? true : undefined,
        is_supplier: !isCust ? true : undefined,
        customer_code: isCust && newCode ? newCode : undefined,
        supplier_code: !isCust && newCode ? newCode : undefined,
        is_corporate: isCust ? newCorp : undefined,
        credit_limit: isCust && newCorp ? newLimit : undefined,
        bank_account: !isCust && newBank ? newBank : undefined,
        qris_payload: newQris.trim() || undefined,
      });
      onContactCreated(updated);
      onChange(updated);
      setAddOpen(false);
      setQuery("");
    } catch (err) {
      setErrMsg(extractApiError(err));
    } finally {
      setSaving(false);
    }
  };

  const handleScanned = (raw: string) => {
    const k = raw.trim().toLowerCase();
    const hit = contacts.find(
      (c) =>
        (c[codeKey] ?? "").toLowerCase() === k ||
        (c.qris_payload ?? "").toLowerCase() === k ||
        c.phone.toLowerCase() === k ||
        c.full_name.toLowerCase() === k
    );
    if (hit) {
      setScanNotFound(null);
      onChange(hit);
      setQuery("");
      setDropdownOpen(false);
    } else {
      setScanNotFound(`Kode "${raw}" tidak cocok dengan ${roleLabel.toLowerCase()} terdaftar.`);
      setQuery(raw);
      setDropdownOpen(true);
    }
  };

  const q = query.trim().toLowerCase();
  const matches = contacts.filter((c) => {
    if (!q) return true;
    return (
      c.full_name.toLowerCase().includes(q) ||
      c.phone.toLowerCase().includes(q) ||
      (c[codeKey] ?? "").toLowerCase().includes(q)
    );
  });

  const pq = promoteSearch.trim().toLowerCase();
  const filteredPromote = promoteCandidates.filter(
    (c) =>
      !pq ||
      c.full_name.toLowerCase().includes(pq) ||
      c.phone.toLowerCase().includes(pq) ||
      (c.customer_code ?? "").toLowerCase().includes(pq) ||
      (c.supplier_code ?? "").toLowerCase().includes(pq)
  );

  const qrData = selected
    ? selected.qris_payload || selected[codeKey] || selected.contact_key
    : "";

  return (
    <div className="space-y-1.5">
      <div className="flex items-center justify-between gap-2">
        <label className="block text-xs font-medium text-slate-700">
          {label ?? roleLabel} {required && "*"}
        </label>
        <button
          type="button"
          onClick={openQuickAdd}
          className="text-[11px] font-semibold text-brand-600 hover:text-brand-700 inline-flex items-center gap-0.5"
        >
          <Plus className="h-3.5 w-3.5" /> {roleLabel} Baru
        </button>
      </div>

      {selected ? (
        <div className="flex items-center gap-3 rounded-lg border border-brand-200 bg-brand-50/50 px-3 py-2">
          <MiniQrThumb data={qrData} />
          <div className="flex-1 min-w-0">
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="font-mono text-[11px] font-bold text-brand-700">{selected[codeKey]}</span>
              {selected.qris_payload && (
                <span className="rounded-full bg-emerald-100 text-emerald-700 px-1.5 py-0.5 text-[9px] font-semibold">
                  QRIS
                </span>
              )}
              {selected.is_customer && selected.is_supplier && (
                <span className="rounded-full bg-amber-100 text-amber-800 px-1.5 py-0.5 text-[9px] font-semibold">
                  Pelanggan &amp; Pemasok
                </span>
              )}
            </div>
            <p className="text-xs font-semibold text-slate-900 truncate">{selected.full_name}</p>
            <p className="text-[11px] text-slate-500 truncate">{selected.phone}</p>
          </div>
          <div className="flex flex-col sm:flex-row gap-1 shrink-0">
            {onPrintQr && (
              <button
                type="button"
                onClick={() => onPrintQr(selected)}
                className="rounded border border-slate-300 bg-white hover:bg-slate-50 px-2 py-1 text-[11px] font-medium text-slate-700 inline-flex items-center gap-1"
                title="Cetak Kartu QR"
              >
                <Printer className="h-3 w-3" /> QR
              </button>
            )}
            <button
              type="button"
              onClick={() => {
                onChange(null);
                setDropdownOpen(true);
              }}
              className="rounded border border-slate-300 bg-white hover:bg-slate-50 px-2 py-1 text-[11px] font-medium text-slate-700"
            >
              Ganti
            </button>
          </div>
        </div>
      ) : (
        <div className="relative">
          <div className="flex gap-1.5">
            <div className="relative flex-1">
              <Search className="h-3.5 w-3.5 text-slate-400 absolute left-2.5 top-2.5" />
              <input
                value={query}
                onFocus={() => setDropdownOpen(true)}
                onBlur={() => window.setTimeout(() => setDropdownOpen(false), 180)}
                onChange={(e) => {
                  setQuery(e.target.value);
                  setScanNotFound(null);
                  setDropdownOpen(true);
                }}
                placeholder={`Cari nama, HP, atau ID ${roleLabel.toLowerCase()}...`}
                className="w-full rounded-lg border border-slate-300 pl-8 pr-3 py-2 text-xs focus:border-brand-500 focus:outline-none"
              />
            </div>
            <button
              type="button"
              onClick={() => setScanOpen(true)}
              className="rounded-lg border border-slate-300 bg-white hover:bg-slate-50 px-2.5 py-2 text-xs font-medium text-slate-700 inline-flex items-center gap-1 shrink-0"
              title={`Scan QR ${roleLabel}`}
            >
              <ScanLine className="h-3.5 w-3.5 text-brand-600" />
              <span className="hidden sm:inline">Scan</span>
            </button>
          </div>

          {dropdownOpen && (
            <div className="absolute z-30 mt-1 w-full max-h-56 overflow-y-auto rounded-lg border border-slate-200 bg-white shadow-lg divide-y divide-slate-100">
              {matches.slice(0, 20).map((c) => (
                <button
                  key={c.contact_key}
                  type="button"
                  onMouseDown={(e) => {
                    e.preventDefault();
                    onChange(c);
                    setQuery("");
                    setDropdownOpen(false);
                  }}
                  className="w-full px-3 py-2 text-left hover:bg-brand-50 flex items-center justify-between gap-2 text-xs"
                >
                  <div className="min-w-0">
                    <p className="font-semibold text-slate-900 truncate">{c.full_name}</p>
                    <p className="text-[11px] text-slate-500 truncate">
                      <span className="font-mono">{c[codeKey]}</span> • {c.phone}
                    </p>
                  </div>
                  {c.qris_payload && (
                    <span className="rounded-full bg-emerald-100 text-emerald-700 px-1.5 py-0.5 text-[9px] font-semibold shrink-0">
                      QRIS
                    </span>
                  )}
                </button>
              ))}
              {matches.length === 0 && (
                <div className="px-3 py-3 text-center text-xs text-slate-500 space-y-1">
                  <p>Tidak ditemukan.</p>
                  <button
                    type="button"
                    onMouseDown={(e) => {
                      e.preventDefault();
                      openQuickAdd();
                    }}
                    className="text-brand-600 font-semibold hover:underline"
                  >
                    + Tambah {roleLabel} Baru
                  </button>
                </div>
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
        title={`Scan QR Kartu ${roleLabel}`}
      />

      {addOpen && (
        <div className="no-print fixed inset-0 z-50 bg-slate-900/60 flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl shadow-xl border border-slate-200 w-full max-w-md overflow-hidden">
            <div className="px-4 py-3 border-b border-slate-200 flex items-center justify-between">
              <h3 className="text-sm font-bold text-slate-900">Tambah {roleLabel} Baru</h3>
              <button type="button" onClick={() => setAddOpen(false)} className="text-slate-400 hover:text-slate-700 p-1">
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="px-4 pt-3 grid grid-cols-2 gap-1.5">
              <button
                type="button"
                onClick={() => { setAddTab("new"); setErrMsg(null); }}
                className={`rounded-lg py-1.5 text-xs font-semibold border transition ${
                  addTab === "new" ? "bg-brand-600 text-white border-brand-600" : "bg-white text-slate-700 border-slate-300"
                }`}
              >
                Input {roleLabel} Baru
              </button>
              <button
                type="button"
                onClick={() => { setAddTab("promote"); setErrMsg(null); }}
                className={`rounded-lg py-1.5 text-xs font-semibold border transition inline-flex items-center justify-center gap-1 ${
                  addTab === "promote" ? "bg-emerald-600 text-white border-emerald-600" : "bg-white text-slate-700 border-slate-300"
                }`}
              >
                <UserCheck className="h-3.5 w-3.5" /> Ambil dari {otherLabel}
              </button>
            </div>

            {addTab === "new" ? (
              <form onSubmit={(e) => void handleQuickCreate(e)} className="p-4 space-y-3">
                {errMsg && (
                  <p className="text-xs text-rose-700 bg-rose-50 border border-rose-200 rounded-lg px-3 py-2">{errMsg}</p>
                )}
                <AutoCodeQrField
                  label={`ID ${roleLabel} (Otomatis)`}
                  value={newCode}
                  editable={false}
                  helper="ID terkunci otomatis & kartu QR siap dicetak"
                />
                <input required value={newName} onChange={(e) => setNewName(e.target.value)} placeholder={`Nama ${roleLabel} / Perusahaan *`} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
                <input required value={newPhone} onChange={(e) => setNewPhone(e.target.value)} placeholder="No. Telepon / WA *" className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
                <input value={newAddress} onChange={(e) => setNewAddress(e.target.value)} placeholder="Alamat (opsional)" className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
                {!isCust && (
                  <input value={newBank} onChange={(e) => setNewBank(e.target.value)} placeholder="Rekening Bank (opsional)" className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
                )}
                <AutoCodeQrField
                  label={`QRIS ${roleLabel} (Opsional)`}
                  value={newQris}
                  editable
                  onChange={setNewQris}
                  placeholder="Tempel payload QRIS jika ada..."
                  qrPayload={newQris.trim() || undefined}
                />
                {isCust && (
                  <div className="flex flex-wrap items-center gap-3 text-xs">
                    <label className="flex items-center gap-1.5 font-medium text-indigo-700">
                      <input type="checkbox" checked={newCorp} onChange={(e) => setNewCorp(e.target.checked)} />
                      Pelanggan Korporat / Pabrik
                    </label>
                    {newCorp && (
                      <input type="number" min={0} value={newLimit} onChange={(e) => setNewLimit(e.target.value)} placeholder="Limit Kredit" className="w-36 rounded-lg border border-slate-300 px-2.5 py-1" />
                    )}
                  </div>
                )}
                <div className="flex justify-end gap-2 pt-2 border-t border-slate-100">
                  <button type="button" onClick={() => setAddOpen(false)} className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium">
                    Batal
                  </button>
                  <button type="submit" disabled={saving} className="rounded-lg bg-brand-600 hover:bg-brand-700 text-white px-4 py-1.5 text-xs font-semibold">
                    {saving ? "Menyimpan..." : "Simpan & Pilih"}
                  </button>
                </div>
              </form>
            ) : (
              <form onSubmit={(e) => void handlePromote(e)} className="p-4 space-y-3">
                {errMsg && (
                  <p className="text-xs text-rose-700 bg-rose-50 border border-rose-200 rounded-lg px-3 py-2">{errMsg}</p>
                )}
                <AutoCodeQrField
                  label={`ID ${roleLabel} Baru (Otomatis)`}
                  value={newCode}
                  editable={false}
                  helper={`Akan ditautkan ke ${otherLabel.toLowerCase()} terpilih (tanpa data dobel)`}
                />
                <input
                  value={promoteSearch}
                  onChange={(e) => setPromoteSearch(e.target.value)}
                  placeholder={`Cari ${otherLabel.toLowerCase()} yang belum jadi ${roleLabel.toLowerCase()}...`}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
                />
                <div className="max-h-40 overflow-y-auto rounded-lg border border-slate-200 divide-y divide-slate-100">
                  {filteredPromote.map((cand) => {
                    const active = promoteChosen?.contact_key === cand.contact_key;
                    return (
                      <button
                        key={cand.contact_key}
                        type="button"
                        onClick={() => {
                          setPromoteChosen(cand);
                          setNewQris(cand.qris_payload ?? "");
                        }}
                        className={`w-full px-3 py-2 text-left text-xs ${active ? "bg-emerald-50 font-semibold" : "hover:bg-slate-50"}`}
                      >
                        <p className="text-slate-900">{cand.full_name}</p>
                        <p className="text-[11px] text-slate-500 font-mono">
                          {cand.supplier_code || cand.customer_code} • {cand.phone}
                        </p>
                      </button>
                    );
                  })}
                  {filteredPromote.length === 0 && (
                    <p className="px-3 py-3 text-center text-xs text-slate-400">
                      Tidak ada {otherLabel.toLowerCase()} yang belum merangkap {roleLabel.toLowerCase()}.
                    </p>
                  )}
                </div>
                {promoteChosen && isCust && (
                  <div className="flex flex-wrap items-center gap-3 text-xs">
                    <label className="flex items-center gap-1.5 font-medium text-indigo-700">
                      <input type="checkbox" checked={newCorp} onChange={(e) => setNewCorp(e.target.checked)} />
                      Korporat / Pabrik
                    </label>
                    {newCorp && (
                      <input type="number" min={0} value={newLimit} onChange={(e) => setNewLimit(e.target.value)} placeholder="Limit Kredit" className="w-36 rounded-lg border border-slate-300 px-2.5 py-1" />
                    )}
                  </div>
                )}
                {promoteChosen && !isCust && (
                  <input value={newBank} onChange={(e) => setNewBank(e.target.value)} placeholder="Rekening Bank (opsional)" className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs" />
                )}
                <div className="flex justify-end gap-2 pt-2 border-t border-slate-100">
                  <button type="button" onClick={() => setAddOpen(false)} className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium">
                    Batal
                  </button>
                  <button type="submit" disabled={saving || !promoteChosen} className="rounded-lg bg-emerald-600 hover:bg-emerald-700 disabled:opacity-50 text-white px-4 py-1.5 text-xs font-semibold">
                    {saving ? "Menautkan..." : `Jadikan ${roleLabel}`}
                  </button>
                </div>
              </form>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
