# AGENTS.md — Pedoman Arsitektur & Pengembangan SynchTech Solution Accounting

Dokumen ini menjadi acuan kerja untuk pengembang dan AI agent pada proyek **SynchTech Solution Accounting v2.0** (diadaptasi dari disiplin rekayasa `service-track-master`). Baca seluruh dokumen ini sebelum menambah fitur atau mengubah skema.

---

## 1. Sumber Kebenaran (Single Source of Truth)

| Dokumen | Menentukan |
|---|---|
| [docs/SynchTech_Solution_Accounting_Final_Blueprint_v2.0.pdf](docs/SynchTech_Solution_Accounting_Final_Blueprint_v2.0.pdf) | Arsitektur hibrida PC + Gateway, SOP, Dual-AI, backup 3-2-1 |
| [docs/erd.md](docs/erd.md) | Skema database, relasi tabel, konvensi kolom sinkronisasi |
| [docs/keputusan/](docs/keputusan/) | Keputusan arsitektur (ADR/KEP) beserta alasan & konsekuensinya |
| [docs/kesalahan-umum.md](docs/kesalahan-umum.md) | Error nyata yang pernah ditemui & cara mengatasinya |
| [docs/glosarium.md](docs/glosarium.md) | Kamus istilah resmi akuntansi Accurate & servis laptop |
| [docs/Manual_Book_SynchTech_v2.0.md](docs/Manual_Book_SynchTech_v2.0.md) | Panduan pengguna & referensi rumus perhitungan |

---

## 2. Arsitektur Berlapis

### Backend (`backend/app/`)
```
api/  ->  schemas/ (validasi deterministik)  ->  services/ (aturan bisnis)  ->  models/ (SQLAlchemy 2.0)  ->  DB
```
- `api/` hanya menangani HTTP, RBAC (`require_roles`), dan `db.commit()`. **Tidak boleh** menulis logika akuntansi/jurnal di router.
- `services/` berisi seluruh aturan bisnis, kalkulasi `Decimal`, jurnal double-entry, validasi SOP, dan mutasi stok. Tidak boleh bergantung pada HTTP/UI.
- `models/` seluruh entitas mewarisi `SyncableEntityMixin` atau `AppendOnlySyncMixin` (`UUID v4`, `node_origin`, `sync_status`).

### Frontend (`frontend/src/`)
```
pages/ & components/  ->  services/endpoints.ts  ->  apiClient.ts (/api relatif)
                              |
                           stores/ (Zustand)
```
- Selalu gunakan path API relatif (`/api/...`) agar reverse proxy Caddy/Tunnel bekerja di LAN maupun internet.
- ID otomatis (`customer_code`, `supplier_code`, `sku`, `ticket_number`, `device_code`, `invoice_number`, `dp_number`) wajib tampil **read-only terkunci** dengan `AutoCodeQrField`.

---

## 3. Aturan Bisnis & Akuntansi yang Tidak Boleh Dilanggar

1. **Pemisahan 3 Entitas Barang:** `BARANG_DAGANG` (Inventory Asset), `BARANG_OPERASIONAL` (Beban Rutin/Consumables), `BARANG_SERVIS` (Titipan pelanggan nilai aset Rp 0 / katalog jasa).
2. **Double-Entry Mutlak:** Setiap dokumen transaksi yang disahkan wajib membentuk jurnal seimbang (`SUM(debit) == SUM(credit) > 0`).
3. **Alokasi Ongkir Proporsional:** Ongkir pembelian barang dagang dikapitalisasi ke HPP masing-masing item secara proporsional berdasarkan subtotal baris; baris terakhir menyerap sisa pembulatan.
4. **Auto-Potong DP:** Nota DP disimpan sebagai Kewajiban Sementara (`2-201`), bukan pendapatan, sampai Faktur Jual diterbitkan atau tiket dibatalkan (`Refund + Biaya Cek == Saldo DP`).
5. **Immutable Ledger & Audit Log:** Tidak ada hapus permanen pada faktur, nota DP, jurnal, maupun `audit_logs` / `ticket_status_histories`. Koreksi dilakukan melalui **Void / Retur** dengan jurnal pembalik penuh & alasan wajib.
6. **SOP Gatekeeper Deterministik (< 1 ms):** Validasi wajib dilakukan di Pydantic/Service (bukan memanggil LLM Ollama). `RUNNING_TEST` ditolak jika diagnosa (kerusakan, tindakan, lokasi IC) kosong.
7. **Mode Indent Part (Unit Tidak Ditinggal):** Status awal `MENUNGGU_PART` (di luar bursa teknisi), wajib DP > 0, otomatis masuk antrean PO sebagai `CUSTOMER_CONFIRMED`; masuk bursa setelah `Unit Tiba`.
8. **Timeline Status & Pengingat Proaktif:** Setiap perubahan status tiket wajib menulis baris ke `ticket_status_histories` dalam transaksi yang sama. Pengingat 3-kategori (`BELUM_DIGARAP`, `TERLAMBAT` dengan tenggat `23:59:59`, `BELUM_DIAMBIL > 7 Hari`) dihitung murni oleh `reminder_service.py`.
9. **Keamanan RBAC & Privasi:** Teknisi dilarang melihat HPP/laba-rugi; Login kartu QR wajib diikuti PIN 4–6 digit; Portal publik `/track/{token}` menyembunyikan nama teknisi/HPP & menyamarkan nomor HP; payload ke Google Gemini AI wajib disanitasi oleh `PIISanitizer`.
10. **Mode Audit Prelaunch:** Dikendalikan **hanya** lewat `AUDIT_PRELAUNCH` di `backend/.env` + restart server (wajib `false` sebelum produksi).

---

## 4. Checklist Menambah Fitur Baru (Extensible Workflow)

Bila menambah tabel / kolom baru:
1. Tambah/ubah model ORM di `backend/app/models/` dan ekspor di `backend/app/models/__init__.py`.
2. Perbarui `backend/schema.sql` (untuk PostgreSQL 16 produksi).
3. Tambahkan migrasi ringan idempoten di `ensure_sqlite_schema_upgrades()` (`backend/app/core/database.py`) agar SQLite lokal ikut ter-upgrade tanpa kehilangan data.
4. Daftarkan tabel pada `SYNC_MODEL_ORDER` (dan `APPEND_ONLY_TABLES` bila immutable) di `backend/app/services/sync_service.py` dengan urutan *parent-before-child*.
5. Tambah logika di `services/`, schema di `schemas/`, route di `api/`, tipe di `frontend/src/types/api.ts`, dan fungsi di `frontend/src/services/endpoints.ts`.
6. Tambah test unit/integrasi di `backend/tests/` dan (bila kritikal) tambahkan skenario di `backend/app/services/selftest_service.py`.
7. Catat keputusan arsitektur baru di `docs/keputusan/KEP-nnn-*.md` dan error non-sepele di `docs/kesalahan-umum.md`.

---

## 5. Definition of Done (DoD)

- [ ] `pytest -q -p no:cacheprovider tests` (dengan `AUDIT_PRELAUNCH=false`) **100% lulus**.
- [ ] `npx.cmd tsc --noEmit && npm.cmd run build` di `frontend/` **0 error**.
- [ ] `POST /api/selftest/run` (atau menu `Setting -> Uji Sistem`) **seluruh skenario LULUS**.
- [ ] Tidak ada query SQL dari string gabungan manual (`prepared statement` / SQLAlchemy ORM saja).
- [ ] Tidak ada kredensial/secret asli atau data pribadi pelanggan di kode/test/dokumentasi.
- [ ] Dokumentasi terkait (`docs/erd.md`, `KEP-nnn`, `kesalahan-umum.md`, `glosarium.md`) diperbarui bila ada perubahan kontrak/aturan.
