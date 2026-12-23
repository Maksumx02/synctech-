import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Printer, UserPlus } from "lucide-react";
import { AppShell } from "../components/AppShell";
import { AutoCodeQrField } from "../components/AutoCodeQrField";
import { ListToolbar } from "../components/ListToolbar";
import { PrintModal, type PrintPayload } from "../components/PrintModal";
import { extractApiError } from "../services/apiClient";
import { masterApi, qrApi } from "../services/endpoints";
import { useInvoiceTemplateStore } from "../stores/invoiceTemplateStore";
import type { Contact } from "../types/api";
import { downloadCsv } from "../utils/exportCsv";
import { exportTablePdf } from "../utils/exportPdf";
import { formatIDR } from "../utils/format";

export function KontakPage({ filterRole }: { filterRole: "all" | "customer" | "supplier" }) {
  const tpl = useInvoiceTemplateStore();
  const [contacts, setContacts] = useState<Contact[]>([]);
  const [search, setSearch] = useState("");
  const [showForm, setShowForm] = useState(false);
  const [msg, setMsg] = useState<{ kind: "ok" | "err"; text: string } | null>(null);
  const [printPayload, setPrintPayload] = useState<PrintPayload | null>(null);

  const [customerCode, setCustomerCode] = useState("");
  const [supplierCode, setSupplierCode] = useState("");
  const [fullName, setFullName] = useState("");
  const [phone, setPhone] = useState("");
  const [address, setAddress] = useState("");
  const [bankAccount, setBankAccount] = useState("");
  const [qrisPayload, setQrisPayload] = useState("");
  const [isCustomer, setIsCustomer] = useState(filterRole !== "supplier");
  const [isSupplier, setIsSupplier] = useState(filterRole === "supplier");
  const [isCorporate, setIsCorporate] = useState(false);
  const [creditLimit, setCreditLimit] = useState("0");

  const fetchNextCodes = useCallback(async () => {
    try {
      const [cRes, sRes] = await Promise.all([
        qrApi.nextCode("customer"),
        qrApi.nextCode("supplier"),
      ]);
      setCustomerCode(cRes.code);
      setSupplierCode(sRes.code);
    } catch {
      // ignore preview error
    }
  }, []);

  const loadAll = useCallback(async () => {
    try {
      const roleParam = filterRole === "all" ? undefined : filterRole;
      setContacts(await masterApi.listContacts(roleParam));
    } catch (err) {
      setMsg({ kind: "err", text: extractApiError(err) });
    }
  }, [filterRole]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const resetForm = () => {
    setFullName("");
    setPhone("");
    setAddress("");
    setBankAccount("");
    setQrisPayload("");
    setIsCustomer(filterRole !== "supplier");
    setIsSupplier(filterRole === "supplier");
    setIsCorporate(false);
    setCreditLimit("0");
    void fetchNextCodes();
  };

  const handleSave = async (afterAction: "stay" | "close" | "new") => {
    setMsg(null);
    if (!isCustomer && !isSupplier) {
      setMsg({ kind: "err", text: "Pilih minimal satu peran: Pelanggan atau Pemasok." });
      return;
    }
    try {
      const created = await masterApi.createContact({
        customer_code: isCustomer && customerCode.trim() ? customerCode.trim() : null,
        supplier_code: isSupplier && supplierCode.trim() ? supplierCode.trim() : null,
        full_name: fullName,
        phone,
        address: address || undefined,
        bank_account: bankAccount || undefined,
        qris_payload: qrisPayload.trim() || null,
        is_customer: isCustomer,
        is_supplier: isSupplier,
        is_corporate: isCorporate,
        credit_limit: isCorporate ? creditLimit : "0",
      });
      setMsg({
        kind: "ok",
        text: `Kontak '${created.full_name}' tersimpan (${[created.customer_code, created.supplier_code].filter(Boolean).join(" / ")}).`,
      });
      await loadAll();
      if (afterAction === "close") setShowForm(false);
      if (afterAction === "new" || afterAction === "close") resetForm();
    } catch (err) {
      setMsg({ kind: "err", text: extractApiError(err) });
    }
  };

  const handlePromoteRole = async (c: Contact, role: "customer" | "supplier") => {
    setMsg(null);
    try {
      await masterApi.updateContact(c.contact_key, {
        is_customer: role === "customer" ? true : undefined,
        is_supplier: role === "supplier" ? true : undefined,
      });
      setMsg({
        kind: "ok",
        text: `'${c.full_name}' kini juga terdaftar sebagai ${role === "supplier" ? "Pemasok" : "Pelanggan"}.`,
      });
      await loadAll();
    } catch (err) {
      setMsg({ kind: "err", text: extractApiError(err) });
    }
  };

  const q = search.trim().toLowerCase();
  const filtered = contacts.filter(
    (c) =>
      !q ||
      c.full_name.toLowerCase().includes(q) ||
      c.phone.toLowerCase().includes(q) ||
      (c.customer_code ?? "").toLowerCase().includes(q) ||
      (c.supplier_code ?? "").toLowerCase().includes(q)
  );

  const pageTitle =
    filterRole === "customer"
      ? "Daftar Pelanggan"
      : filterRole === "supplier"
      ? "Daftar Pemasok"
      : "Pelanggan & Pemasok";

  return (
    <AppShell
      title={pageTitle}
      subtitle="Satu kontak dapat merangkap Pelanggan sekaligus Pemasok dengan ID otomatis"
    >
      {msg && (
        <div className={`mb-4 rounded-lg px-4 py-2.5 text-sm border ${msg.kind === "ok" ? "bg-emerald-50 border-emerald-200 text-emerald-800" : "bg-rose-50 border-rose-200 text-rose-700"}`}>
          {msg.text}
        </div>
      )}

      <ListToolbar
        newLabel="Kontak Baru"
        onNew={() => {
          resetForm();
          setShowForm((v) => !v);
        }}
        onPrint={() => window.print()}
        onExport={() =>
          downloadCsv(
            `kontak-${filterRole}.csv`,
            ["ID Pelanggan", "ID Pemasok", "Nama", "Telepon", "Alamat", "Rekening", "Pelanggan", "Pemasok", "Limit Kredit"],
            filtered.map((c) => [
              c.customer_code ?? "",
              c.supplier_code ?? "",
              c.full_name,
              c.phone,
              c.address ?? "",
              c.bank_account ?? "",
              c.is_customer ? "Ya" : "Tidak",
              c.is_supplier ? "Ya" : "Tidak",
              c.credit_limit,
            ])
          )
        }
        onRefresh={() => void loadAll()}
        onExportPdf={() =>
          exportTablePdf({
            filename: `kontak-${filterRole}.pdf`,
            title: pageTitle,
            headers: ["ID Pelanggan", "ID Pemasok", "Nama", "Telepon", "Peran"],
            rows: filtered.map((c) => [
              c.customer_code ?? "-",
              c.supplier_code ?? "-",
              c.full_name,
              c.phone,
              [c.is_customer ? "Pelanggan" : "", c.is_supplier ? "Pemasok" : ""].filter(Boolean).join(" & "),
            ]),
            companyName: tpl.companyName,
            companyAddress: tpl.companyAddress,
          })
        }
        searchValue={search}
        onSearchChange={setSearch}
        searchPlaceholder="Cari ID / nama / telepon..."
      />

      {showForm && (
        <form
          onSubmit={(e: FormEvent) => {
            e.preventDefault();
            void handleSave("stay");
          }}
          className="mb-5 bg-white rounded-xl border border-slate-200 p-5 space-y-3"
        >
          <h2 className="font-semibold text-sm flex items-center gap-2">
            <UserPlus className="h-4 w-4 text-brand-600" />
            Tambah Kontak Terpadu (ID &amp; QR otomatis)
          </h2>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {isCustomer && (
              <AutoCodeQrField
                label="ID Pelanggan (Otomatis)"
                value={customerCode}
                editable={false}
                helper="ID terkunci otomatis & kartu QR siap dicetak"
              />
            )}
            {isSupplier && (
              <AutoCodeQrField
                label="ID Pemasok (Otomatis)"
                value={supplierCode}
                editable={false}
                helper="ID terkunci otomatis & kartu QR siap dicetak"
              />
            )}
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            <input required value={fullName} onChange={(e) => setFullName(e.target.value)} placeholder="Nama Lengkap / Perusahaan *" className="rounded-lg border border-slate-300 px-3 py-2 text-sm" />
            <input required value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="No. Telepon / WA *" className="rounded-lg border border-slate-300 px-3 py-2 text-sm" />
            <input value={address} onChange={(e) => setAddress(e.target.value)} placeholder="Alamat" className="rounded-lg border border-slate-300 px-3 py-2 text-sm" />
            <input value={bankAccount} onChange={(e) => setBankAccount(e.target.value)} placeholder="Rekening Bank (opsional)" className="rounded-lg border border-slate-300 px-3 py-2 text-sm" />
          </div>

          <AutoCodeQrField
            label="QRIS Pelanggan / Pemasok (Opsional)"
            value={qrisPayload}
            editable
            onChange={setQrisPayload}
            placeholder="Tempel payload QRIS / kode pembayaran pelanggan/pemasok..."
            helper="Biarkan kosong jika tidak memiliki QRIS khusus"
            qrPayload={qrisPayload.trim() || undefined}
          />
          <div className="flex flex-wrap items-center gap-5 text-xs">
            <label className="flex items-center gap-2 font-medium text-slate-800">
              <input type="checkbox" checked={isCustomer} onChange={(e) => setIsCustomer(e.target.checked)} />
              Sebagai Pelanggan
            </label>
            <label className="flex items-center gap-2 font-medium text-slate-800">
              <input type="checkbox" checked={isSupplier} onChange={(e) => setIsSupplier(e.target.checked)} />
              Sebagai Pemasok
            </label>
            {isCustomer && (
              <label className="flex items-center gap-2 font-medium text-indigo-700">
                <input type="checkbox" checked={isCorporate} onChange={(e) => setIsCorporate(e.target.checked)} />
                Korporat (Piutang Usaha)
              </label>
            )}
            {isCustomer && isCorporate && (
              <input type="number" min={0} value={creditLimit} onChange={(e) => setCreditLimit(e.target.value)} placeholder="Limit Kredit (Rp)" className="w-40 rounded-lg border border-slate-300 px-2.5 py-1.5" />
            )}
          </div>
          <div className="flex flex-wrap justify-end gap-2 pt-2 border-t border-slate-100">
            <button type="button" onClick={() => setShowForm(false)} className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium">
              Tutup
            </button>
            <button type="submit" className="rounded-lg bg-brand-600 text-white px-4 py-1.5 text-xs font-semibold">
              Simpan
            </button>
            <button type="button" onClick={() => void handleSave("close")} className="rounded-lg bg-slate-800 text-white px-4 py-1.5 text-xs font-semibold">
              Simpan &amp; Tutup
            </button>
            <button type="button" onClick={() => void handleSave("new")} className="rounded-lg bg-emerald-600 text-white px-4 py-1.5 text-xs font-semibold">
              Simpan &amp; Baru
            </button>
          </div>
        </form>
      )}

      <div className="print-target bg-white rounded-xl border border-slate-200 p-4 overflow-x-auto">
        <table className="w-full text-xs">
          <thead>
            <tr className="text-left text-slate-500 border-b">
              <th className="py-2 pr-2">ID Otomatis</th>
              <th className="py-2 pr-2">Nama</th>
              <th className="py-2 pr-2">Telepon</th>
              <th className="py-2 pr-2">Peran</th>
              <th className="py-2 pr-2">Keterangan</th>
              <th className="no-print py-2">Aksi</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {filtered.map((c) => {
              const idText = [c.customer_code, c.supplier_code].filter(Boolean).join(" / ");
              return (
                <tr key={c.contact_key}>
                  <td className="py-2.5 pr-2 font-mono text-[11px] font-semibold">{idText}</td>
                  <td className="py-2.5 pr-2 font-semibold text-slate-900">{c.full_name}</td>
                  <td className="py-2.5 pr-2">{c.phone}</td>
                  <td className="py-2.5 pr-2 space-x-1">
                    {c.is_customer && (
                      <span className="inline-block rounded-full bg-brand-100 text-brand-700 px-2 py-0.5 text-[10px] font-semibold">
                        Pelanggan
                      </span>
                    )}
                    {c.is_supplier && (
                      <span className="inline-block rounded-full bg-amber-100 text-amber-800 px-2 py-0.5 text-[10px] font-semibold">
                        Pemasok
                      </span>
                    )}
                    {c.qris_payload && (
                      <span className="inline-block rounded-full bg-emerald-100 text-emerald-700 px-2 py-0.5 text-[10px] font-semibold">
                        QRIS
                      </span>
                    )}
                  </td>
                  <td className="py-2.5 pr-2 text-slate-500">
                    {c.is_corporate ? `Korporat (${formatIDR(c.credit_limit)})` : c.bank_account ?? "-"}
                  </td>
                  <td className="no-print py-2.5 flex flex-wrap gap-1">
                    {!c.is_supplier && (
                      <button
                        type="button"
                        onClick={() => void handlePromoteRole(c, "supplier")}
                        className="rounded border border-amber-300 text-amber-800 px-2 py-1 hover:bg-amber-50"
                      >
                        + Pemasok
                      </button>
                    )}
                    {!c.is_customer && (
                      <button
                        type="button"
                        onClick={() => void handlePromoteRole(c, "customer")}
                        className="rounded border border-brand-300 text-brand-700 px-2 py-1 hover:bg-brand-50"
                      >
                        + Pelanggan
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={() =>
                        setPrintPayload({
                          kind: "qr-label",
                          title: c.full_name,
                          subtitle: c.qris_payload ? `QRIS • ${c.phone}` : c.phone,
                          codeText: c.customer_code ?? c.supplier_code ?? "",
                          qrPath: qrApi.renderPath(c.qris_payload || c.customer_code || c.supplier_code || c.contact_key),
                          size: "40x30",
                        })
                      }
                      className="rounded border border-slate-200 px-2 py-1 hover:bg-slate-50 flex items-center gap-1"
                    >
                      <Printer className="h-3 w-3" /> Kartu
                    </button>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      <PrintModal payload={printPayload} onClose={() => setPrintPayload(null)} />
    </AppShell>
  );
}
