import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { AlertCircle, CheckCircle2, Printer } from "lucide-react";
import { AppShell } from "../components/AppShell";
import { AutoCodeQrField } from "../components/AutoCodeQrField";
import { ListToolbar } from "../components/ListToolbar";
import { PrintModal, type PrintPayload } from "../components/PrintModal";
import { extractApiError } from "../services/apiClient";
import { masterApi, qrApi, transactionsApi } from "../services/endpoints";
import { useAuditStore } from "../stores/auditStore";
import { useAuthStore } from "../stores/authStore";
import { useInvoiceTemplateStore } from "../stores/invoiceTemplateStore";
import type { Brand, Category, DeviceType, ItemFull, StockOpname } from "../types/api";
import { downloadCsv } from "../utils/exportCsv";
import { exportTablePdf } from "../utils/exportPdf";
import { buildStandardizedPartName, formatIDR } from "../utils/format";

export type BarangView = "daftar" | "kategori-merk" | "opname";

export function BarangJasaPage({ view }: { view: BarangView }) {
  const user = useAuthStore((s) => s.user);
  const tpl = useInvoiceTemplateStore();
  const auditMode = useAuditStore((s) => s.auditMode);
  const isSpvUp =
    user?.role === "SPV" || user?.role === "MANAGER" || user?.role === "OWNER" || (auditMode && user?.role === "ADMIN_KASIR");
  const isManagerUp = user?.role === "MANAGER" || user?.role === "OWNER";

  const [search, setSearch] = useState("");
  const [filterKind, setFilterKind] = useState<"ALL" | "SPAREPART" | "AKSESORIS" | "JASA" | "OPERASIONAL">("ALL");
  const [showAdd, setShowAdd] = useState(false);
  const [msg, setMsg] = useState<{ kind: "ok" | "err"; text: string } | null>(null);
  const [printPayload, setPrintPayload] = useState<PrintPayload | null>(null);

  const [items, setItems] = useState<ItemFull[]>([]);
  const [brands, setBrands] = useState<Brand[]>([]);
  const [deviceTypes, setDeviceTypes] = useState<DeviceType[]>([]);
  const [categories, setCategories] = useState<Category[]>([]);
  const [opnames, setOpnames] = useState<StockOpname[]>([]);

  const [itemKind, setItemKind] = useState<"BARANG_DAGANG" | "BARANG_SERVIS">("BARANG_DAGANG");
  const [newSku, setNewSku] = useState("");
  const [newCatId, setNewCatId] = useState("");
  const [newBrandId, setNewBrandId] = useState("");
  const [newSpec, setNewSpec] = useState("");
  const [newLockedParams, setNewLockedParams] = useState<Record<string, string>>({});
  const [newSellPrice, setNewSellPrice] = useState("0");
  const [newWarranty, setNewWarranty] = useState(30);
  const [newMinStock, setNewMinStock] = useState(2);

  const fetchNextSku = useCallback(async (kind: "BARANG_DAGANG" | "BARANG_SERVIS") => {
    try {
      const res = await qrApi.nextCode(kind === "BARANG_SERVIS" ? "service" : "item");
      setNewSku(res.code);
    } catch {
      // ignore preview error
    }
  }, []);

  const [newBrand, setNewBrand] = useState("");
  const [newDeviceType, setNewDeviceType] = useState("");
  const [newCatName, setNewCatName] = useState("");
  const [newCatKind, setNewCatKind] = useState<"BARANG_DAGANG" | "BARANG_SERVIS">("BARANG_DAGANG");
  const [newCatIsSpare, setNewCatIsSpare] = useState(true);

  const [opItemId, setOpItemId] = useState("");
  const [opPhysical, setOpPhysical] = useState(0);
  const [opNotes, setOpNotes] = useState("");

  const loadAll = useCallback(async () => {
    try {
      const [it, b, dt, c] = await Promise.all([
        masterApi.listItems(),
        masterApi.listBrands(),
        masterApi.listDeviceTypes(),
        masterApi.listCategories(),
      ]);
      setItems(it as ItemFull[]);
      setBrands(b);
      setDeviceTypes(dt);
      setCategories(c);
      if (isManagerUp) setOpnames(await transactionsApi.listStockOpnames());
    } catch (err) {
      setMsg({ kind: "err", text: extractApiError(err) });
    }
  }, [isManagerUp]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const activeCategory = categories.find((c) => c.id === newCatId);
  const activeBrand = brands.find((b) => b.id === newBrandId);
  const previewName = useMemo(() => {
    if (!activeCategory) return "";
    return buildStandardizedPartName({
      categoryName: activeCategory.name,
      brandName: activeBrand?.name,
      seriesSpec: newSpec,
      lockedParams: newLockedParams,
      paramDefs: activeCategory.parameter_definitions,
    });
  }, [activeCategory, activeBrand, newSpec, newLockedParams]);

  const handleSaveItem = async (after: "stay" | "close" | "new") => {
    setMsg(null);
    try {
      const created = await masterApi.createItem({
        sku: newSku.trim() || null,
        category_id: newCatId,
        brand_id: itemKind === "BARANG_DAGANG" ? newBrandId || null : null,
        series_spec: newSpec,
        locked_params: newLockedParams,
        unit: itemKind === "BARANG_SERVIS" ? "jasa" : "pcs",
        default_sell_price: newSellPrice,
        default_warranty_days: newWarranty,
        min_stock_alert: itemKind === "BARANG_DAGANG" ? newMinStock : 0,
      });
      await loadAll();
      if (after === "close") setShowAdd(false);
      if (after === "new" || after === "close") {
        setNewSpec("");
        setNewLockedParams({});
        void fetchNextSku(itemKind);
      }
      setMsg({ kind: "ok", text: `${itemKind === "BARANG_SERVIS" ? "Jasa" : "Barang"} '${created.standardized_name}' (${created.sku}) tersimpan.` });
    } catch (err) {
      setMsg({ kind: "err", text: extractApiError(err) });
    }
  };

  const q = search.trim().toLowerCase();
  const catById = Object.fromEntries(categories.map((c) => [c.id, c]));
  const filteredItems = items.filter((i) => {
    const matchText = !q || i.standardized_name.toLowerCase().includes(q) || i.sku.toLowerCase().includes(q);
    if (!matchText) return false;
    if (filterKind === "ALL") return true;
    const cat = catById[i.category_id];
    if (filterKind === "JASA") return i.entity_type === "BARANG_SERVIS";
    if (filterKind === "OPERASIONAL") return i.entity_type === "BARANG_OPERASIONAL";
    if (filterKind === "AKSESORIS") return i.entity_type === "BARANG_DAGANG" && cat?.name.toLowerCase().includes("aksesoris");
    return i.entity_type === "BARANG_DAGANG" && !cat?.name.toLowerCase().includes("aksesoris");
  });
  const dagangItems = items.filter((i) => i.entity_type === "BARANG_DAGANG");
  const lowStock = dagangItems.filter((i) => i.min_stock_alert > 0 && i.stock_available <= i.min_stock_alert);

  const metaByView = {
    daftar: { title: "Barang (Sparepart & Aksesoris) & Jasa", sub: "Persediaan sparepart, aksesoris, layanan jasa, serta operasional/rutin" },
    "kategori-merk": { title: "Jenis Perangkat, Merk & Kategori", sub: "Taksonomi master terkunci (SPV+ dapat menambah jenis perangkat baru)" },
    opname: { title: "Penyesuaian Stok (Opname)", sub: "Hitung fisik & persetujuan selisih stok" },
  }[view];

  return (
    <AppShell title={metaByView.title} subtitle={metaByView.sub}>
      {msg && (
        <div className={`mb-4 rounded-lg px-4 py-2.5 text-sm border ${msg.kind === "ok" ? "bg-emerald-50 border-emerald-200 text-emerald-800" : "bg-rose-50 border-rose-200 text-rose-700"}`}>
          {msg.text}
        </div>
      )}

      {view === "daftar" && (
        <>
          {lowStock.length > 0 && (
            <div className="mb-4 rounded-xl bg-amber-50 border border-amber-200 px-4 py-3 text-xs text-amber-900 flex gap-2">
              <AlertCircle className="h-4 w-4 text-amber-600 shrink-0 mt-0.5" />
              <p>
                <strong>Stok Minimum ({lowStock.length}):</strong>{" "}
                {lowStock.map((i) => `${i.standardized_name} (sisa ${i.stock_available})`).join(" • ")}
              </p>
            </div>
          )}

          <ListToolbar
            newLabel={isSpvUp ? "Barang / Jasa Baru" : undefined}
            onNew={
              isSpvUp
                ? () => {
                    setShowAdd((v) => {
                      const next = !v;
                      if (next && !newSku) void fetchNextSku(itemKind);
                      return next;
                    });
                  }
                : undefined
            }
            onPrint={() => window.print()}
            onExport={() =>
              downloadCsv(
                "daftar-barang-jasa.csv",
                ["SKU", "Entitas", "Nama Baku", "Fisik", "Reserved", "Tersedia", "HPP Average", "Harga Jual"],
                filteredItems.map((i) => [
                  i.sku,
                  i.entity_type,
                  i.standardized_name,
                  i.stock_on_hand,
                  i.stock_reserved,
                  i.stock_available,
                  i.hpp_average,
                  i.default_sell_price,
                ])
              )
            }
            onRefresh={() => void loadAll()}
            onExportPdf={() =>
              exportTablePdf({
                filename: "daftar-barang-aksesoris-jasa.pdf",
                title: "Daftar Barang (Sparepart & Aksesoris) & Jasa",
                headers: ["SKU", "Nama", "Tipe", "Fisik", "Tersedia", "HPP Avg", "Harga Jual"],
                rows: filteredItems.map((i) => [
                  i.sku,
                  i.standardized_name,
                  i.entity_type,
                  i.stock_on_hand,
                  i.stock_available,
                  formatIDR(i.hpp_average),
                  formatIDR(i.default_sell_price),
                ]),
                companyName: tpl.companyName,
                companyAddress: tpl.companyAddress,
              })
            }
            searchValue={search}
            onSearchChange={setSearch}
            searchPlaceholder="Cari SKU atau nama barang/jasa..."
          />

          <div className="mb-3 flex flex-wrap gap-1.5">
            {(
              [
                ["ALL", "Semua"],
                ["SPAREPART", "Sparepart"],
                ["AKSESORIS", "Aksesoris"],
                ["JASA", "Jasa"],
                ["OPERASIONAL", "Operasional"],
              ] as const
            ).map(([k, lbl]) => (
              <button
                key={k}
                type="button"
                onClick={() => setFilterKind(k)}
                className={`rounded-full px-3 py-1 text-xs font-semibold border transition ${
                  filterKind === k
                    ? "bg-brand-600 text-white border-brand-600"
                    : "bg-white text-slate-600 border-slate-200 hover:bg-slate-50"
                }`}
              >
                {lbl}
              </button>
            ))}
          </div>

          {showAdd && isSpvUp && (
            <form
              onSubmit={(e: FormEvent) => {
                e.preventDefault();
                void handleSaveItem("stay");
              }}
              className="mb-4 bg-white rounded-xl border border-slate-200 p-5 space-y-3"
            >
              <div className="grid grid-cols-2 gap-2">
                <button
                  type="button"
                  onClick={() => {
                    setItemKind("BARANG_DAGANG");
                    setNewCatId("");
                    setNewLockedParams({});
                    void fetchNextSku("BARANG_DAGANG");
                  }}
                  className={`rounded-lg py-2 text-xs font-semibold border ${itemKind === "BARANG_DAGANG" ? "bg-brand-600 text-white border-brand-600" : "bg-white text-slate-700 border-slate-300"}`}
                >
                  Barang Dagang
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setItemKind("BARANG_SERVIS");
                    setNewCatId("");
                    setNewLockedParams({});
                    void fetchNextSku("BARANG_SERVIS");
                  }}
                  className={`rounded-lg py-2 text-xs font-semibold border ${itemKind === "BARANG_SERVIS" ? "bg-brand-600 text-white border-brand-600" : "bg-white text-slate-700 border-slate-300"}`}
                >
                  Jasa Servis
                </button>
              </div>

              <AutoCodeQrField
                label={itemKind === "BARANG_SERVIS" ? "ID / Kode Jasa (Otomatis)" : "ID / SKU Barang (Otomatis)"}
                value={newSku}
                editable={false}
                helper="Kode & QR otomatis terkunci (tidak dapat diubah)"
              />

              <div className="grid grid-cols-1 md:grid-cols-3 gap-2">
                <select required value={newCatId} onChange={(e) => { setNewCatId(e.target.value); setNewLockedParams({}); }} className="rounded-lg border border-slate-300 px-3 py-2 text-xs">
                  <option value="">Kategori...</option>
                  {categories.filter((c) => c.entity_type === itemKind).map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
                </select>
                {itemKind === "BARANG_DAGANG" && (
                  <select value={newBrandId} onChange={(e) => setNewBrandId(e.target.value)} className="rounded-lg border border-slate-300 px-3 py-2 text-xs">
                    <option value="">Merk...</option>
                    {brands.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
                  </select>
                )}
                <input required value={newSpec} onChange={(e) => setNewSpec(e.target.value)} placeholder={itemKind === "BARANG_SERVIS" ? "Nama Layanan Jasa *" : "Seri / Spek *"} className="rounded-lg border border-slate-300 px-3 py-2 text-xs" />
              </div>
              {activeCategory && activeCategory.parameter_definitions.length > 0 && (
                <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
                  {activeCategory.parameter_definitions.map((def) => (
                    <select key={def.id} required={def.is_required} value={newLockedParams[def.param_name] ?? ""} onChange={(e) => setNewLockedParams((p) => ({ ...p, [def.param_name]: e.target.value }))} className="rounded-lg border border-slate-300 px-3 py-2 text-xs">
                      <option value="">Pilih {def.param_name}...</option>
                      {def.allowed_values.map((v) => <option key={v} value={v}>{v}</option>)}
                    </select>
                  ))}
                </div>
              )}
              {previewName && <p className="text-xs bg-brand-50 text-brand-900 rounded-lg px-3 py-1.5">Nama Baku: <strong>{previewName}</strong></p>}
              <div className="grid grid-cols-3 gap-2">
                <input type="number" min={0} value={newSellPrice} onChange={(e) => setNewSellPrice(e.target.value)} placeholder="Harga Jual" className="rounded-lg border border-slate-300 px-3 py-2 text-xs" />
                <select value={newWarranty} onChange={(e) => setNewWarranty(Number(e.target.value))} className="rounded-lg border border-slate-300 px-3 py-2 text-xs">
                  <option value={0}>Tanpa Garansi</option>
                  <option value={7}>Garansi 1 Minggu</option>
                  <option value={30}>Garansi 1 Bulan</option>
                  <option value={90}>Garansi 3 Bulan</option>
                </select>
                <input type="number" min={0} value={newMinStock} onChange={(e) => setNewMinStock(Number(e.target.value))} placeholder="Stok Min" className="rounded-lg border border-slate-300 px-3 py-2 text-xs" />
              </div>
              <div className="flex justify-end gap-2 pt-2 border-t border-slate-100">
                <button type="button" onClick={() => setShowAdd(false)} className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs">Tutup</button>
                <button type="submit" className="rounded-lg bg-brand-600 text-white px-4 py-1.5 text-xs font-semibold">Simpan</button>
                <button type="button" onClick={() => void handleSaveItem("close")} className="rounded-lg bg-slate-800 text-white px-4 py-1.5 text-xs font-semibold">Simpan &amp; Tutup</button>
                <button type="button" onClick={() => void handleSaveItem("new")} className="rounded-lg bg-emerald-600 text-white px-4 py-1.5 text-xs font-semibold">Simpan &amp; Baru</button>
              </div>
            </form>
          )}

          <div className="print-target bg-white rounded-xl border border-slate-200 p-4 overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="text-left text-slate-500 border-b">
                  <th className="py-2 pr-2">SKU</th>
                  <th className="py-2 pr-2">Nama Barang / Beban</th>
                  <th className="py-2 pr-2">Tipe</th>
                  <th className="py-2 pr-2">Fisik</th>
                  <th className="py-2 pr-2">Tersedia</th>
                  <th className="py-2 pr-2">HPP Avg</th>
                  <th className="py-2 pr-2">Harga Jual</th>
                  <th className="no-print py-2">Label</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filteredItems.map((i) => (
                  <tr key={i.id}>
                    <td className="py-2 pr-2 font-mono">{i.sku}</td>
                    <td className="py-2 pr-2 font-medium">{i.standardized_name}</td>
                    <td className="py-2 pr-2 text-slate-500">{i.entity_type}</td>
                    <td className="py-2 pr-2">{i.stock_on_hand}</td>
                    <td className="py-2 pr-2 font-bold">{i.stock_available}</td>
                    <td className="py-2 pr-2">{formatIDR(i.hpp_average)}</td>
                    <td className="py-2 pr-2 font-semibold">{formatIDR(i.default_sell_price)}</td>
                    <td className="no-print py-2">
                      <button
                        type="button"
                        onClick={() =>
                          setPrintPayload({
                            kind: "qr-label",
                            title: i.standardized_name,
                            subtitle: formatIDR(i.default_sell_price),
                            codeText: i.sku,
                            qrPath: qrApi.renderPath(i.sku),
                            size: "30x20",
                          })
                        }
                        className="rounded border border-slate-200 px-2 py-1 hover:bg-slate-50 flex items-center gap-1"
                      >
                        <Printer className="h-3 w-3" /> QR
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}

      {view === "kategori-merk" && (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
          <div className="bg-white rounded-xl border border-slate-200 p-5 space-y-3">
            <h2 className="font-semibold text-sm">Master Jenis Perangkat ({deviceTypes.length})</h2>
            <p className="text-[11px] text-slate-500">Laptop, CPU, Printer, Proyektor, dll (SPV+ dapat menambah).</p>
            {isSpvUp && (
              <form
                onSubmit={async (e) => {
                  e.preventDefault();
                  setMsg(null);
                  try {
                    await masterApi.createDeviceType(newDeviceType);
                    setNewDeviceType("");
                    setMsg({ kind: "ok", text: "Jenis perangkat baru berhasil ditambahkan." });
                    await loadAll();
                  } catch (err) {
                    setMsg({ kind: "err", text: extractApiError(err) });
                  }
                }}
                className="flex gap-2"
              >
                <input required value={newDeviceType} onChange={(e) => setNewDeviceType(e.target.value)} placeholder="mis. Monitor, UPS..." className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm" />
                <button type="submit" className="rounded-lg bg-brand-600 text-white px-4 py-2 text-xs font-semibold">Simpan</button>
              </form>
            )}
            <div className="flex flex-wrap gap-1.5">
              {deviceTypes.map((dt) => (
                <span key={dt.id} className="rounded-full bg-brand-50 border border-brand-200 text-brand-800 px-2.5 py-1 text-xs font-medium">
                  {dt.name}
                </span>
              ))}
            </div>
          </div>

          <div className="bg-white rounded-xl border border-slate-200 p-5 space-y-3">
            <h2 className="font-semibold text-sm">Master Merk ({brands.length})</h2>
            {isSpvUp && (
              <form
                onSubmit={async (e) => {
                  e.preventDefault();
                  await masterApi.createBrand(newBrand);
                  setNewBrand("");
                  await loadAll();
                }}
                className="flex gap-2"
              >
                <input required value={newBrand} onChange={(e) => setNewBrand(e.target.value)} placeholder="Merk baru..." className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm" />
                <button type="submit" className="rounded-lg bg-brand-600 text-white px-4 py-2 text-xs font-semibold">Simpan</button>
              </form>
            )}
            <div className="flex flex-wrap gap-1.5">
              {brands.map((b) => <span key={b.id} className="rounded-full bg-slate-100 px-2.5 py-1 text-xs">{b.name}</span>)}
            </div>
          </div>

          <div className="bg-white rounded-xl border border-slate-200 p-5 space-y-3">
            <h2 className="font-semibold text-sm">Master Kategori ({categories.length})</h2>
            {isSpvUp && (
              <form
                onSubmit={async (e) => {
                  e.preventDefault();
                  await masterApi.createCategory({ name: newCatName, entity_type: newCatKind, is_sparepart: newCatKind === "BARANG_DAGANG" && newCatIsSpare });
                  setNewCatName("");
                  await loadAll();
                }}
                className="space-y-2"
              >
                <div className="flex gap-2">
                  <select value={newCatKind} onChange={(e) => setNewCatKind(e.target.value as "BARANG_DAGANG" | "BARANG_SERVIS")} className="rounded-lg border border-slate-300 px-2 py-2 text-xs">
                    <option value="BARANG_DAGANG">Barang</option>
                    <option value="BARANG_SERVIS">Jasa</option>
                  </select>
                  <input required value={newCatName} onChange={(e) => setNewCatName(e.target.value)} placeholder="Kategori baru..." className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm" />
                  <button type="submit" className="rounded-lg bg-brand-600 text-white px-4 py-2 text-xs font-semibold">Simpan</button>
                </div>
                <label className="flex items-center gap-2 text-xs text-slate-600">
                  <input type="checkbox" checked={newCatIsSpare} onChange={(e) => setNewCatIsSpare(e.target.checked)} />
                  Kategori Sparepart (parameter terkunci)
                </label>
              </form>
            )}
            <div className="divide-y divide-slate-100 text-xs">
              {categories.map((c) => (
                <div key={c.id} className="py-1.5 flex justify-between">
                  <span className="font-medium">{c.name}</span>
                  <span className="text-slate-500">{c.entity_type}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {view === "opname" && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          {isSpvUp && (
            <form
              onSubmit={async (e) => {
                e.preventDefault();
                await transactionsApi.createStockOpname({
                  notes: opNotes || undefined,
                  lines: [{ item_id: opItemId, physical_qty: opPhysical, notes: opNotes || undefined }],
                });
                setOpNotes("");
                setMsg({ kind: "ok", text: "Draf penyesuaian stok opname tersimpan." });
                await loadAll();
              }}
              className="bg-white rounded-xl border border-slate-200 p-5 space-y-3 h-fit"
            >
              <h2 className="font-semibold text-sm">Input Penyesuaian Stok (Opname)</h2>
              <select required value={opItemId} onChange={(e) => setOpItemId(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm">
                <option value="">Pilih Barang Dagang...</option>
                {dagangItems.map((i) => <option key={i.id} value={i.id}>{i.standardized_name} (sistem {i.stock_on_hand})</option>)}
              </select>
              <input type="number" min={0} value={opPhysical} onChange={(e) => setOpPhysical(Number(e.target.value))} placeholder="Jumlah Fisik" className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
              <input value={opNotes} onChange={(e) => setOpNotes(e.target.value)} placeholder="Catatan selisih..." className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
              <button type="submit" className="w-full rounded-lg bg-brand-600 text-white py-2 text-xs font-semibold">Simpan</button>
            </form>
          )}
          {isManagerUp && (
            <div className="bg-white rounded-xl border border-slate-200 p-4 divide-y divide-slate-100 text-xs">
              <h2 className="font-semibold text-sm pb-2">Persetujuan Opname</h2>
              {opnames.map((op) => (
                <div key={op.id} className="py-2.5 flex items-center justify-between">
                  <div>
                    <p className="font-mono font-bold">{op.opname_number}</p>
                    <p className="text-slate-500">{op.status} • {op.lines.length} item</p>
                  </div>
                  {op.status !== "APPROVED" && (
                    <button
                      type="button"
                      onClick={async () => {
                        await transactionsApi.approveStockOpname(op.id);
                        setMsg({ kind: "ok", text: "Penyesuaian stok disetujui." });
                        await loadAll();
                      }}
                      className="rounded-lg bg-emerald-600 text-white px-3 py-1.5 font-semibold flex items-center gap-1"
                    >
                      <CheckCircle2 className="h-3.5 w-3.5" /> Setujui
                    </button>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      <PrintModal payload={printPayload} onClose={() => setPrintPayload(null)} />
    </AppShell>
  );
}
