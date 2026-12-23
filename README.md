# SynchTech Solution Accounting v2.0

Sistem **Akuntansi Double-Entry & Manajemen Servis Laptop/Perangkat** bergaya **Accurate 5** dengan ekosistem QR Code, multi-item Penjualan & Pembelian, Pengingat Servis Proaktif, Timeline Riwayat Status Kronologis, RBAC 5 Role, Dual-AI Hybrid, serta arsitektur hibrida (`PC Server Utama` + `Mini Gateway 24/7`).

---

## Cara Cepat 1-Klik (Windows)

### 1. Instalasi Pertama Kali
Klik 2x **`setup.bat`** di folder proyek ini (atau jalankan `.\setup.ps1` di PowerShell). Skrip otomatis:
- Membuat `backend\.venv` dan memasang dependensi Python (`requirements.txt`).
- Menyiapkan `backend\.env` dari `.env.example` bila belum ada.
- Menjalankan `seed.py` (idempoten).
- Membangun frontend React (`npm install && npm run build`).

### 2. Menjalankan Aplikasi
Klik 2x **`run.bat`** (atau `.\run.ps1`). Server FastAPI otomatis menyala di `http://127.0.0.1:8000` dan browser langsung terbuka.

---

## Akun Uji Awal

| Role | Username | Password |
|---|---|---|
| Owner | `owner` | `Owner@2026!ChangeMe` |
| Manager | `manager` | `Manager@2026!ChangeMe` |
| Supervisor (SPV) | `spv` | `Spv@2026!ChangeMe` |
| Admin / Kasir | `kasir` | `Kasir@2026!ChangeMe` |
| Teknisi | `teknisi1` | `Teknisi1@2026!ChangeMe` |

> **Mode Audit Prelaunch:** `backend/.env` menggunakan `AUDIT_PRELAUNCH=true` agar Admin/Kasir dapat menguji fungsi SPV selama masa audit. Wajib ubah menjadi `false` dan restart server sebelum produksi.

---

## Fitur Utama

- **Servis & Monitoring Proaktif:** Tanda Terima Barang (Unit Ditinggal vs Mode Indent Part Wajib DP), Unit Persisten (`DEV-...`), **Timeline Riwayat Status Kronologis**, Panel Master-Detail, **Pengingat Servis 3-Kategori** (*Belum Digarap*, *Terlambat*, *Belum Diambil > 7 Hari*) lengkap Banner Global & Badge Sidebar, serta Portal Publik `/track/{token}`.
- **Lembar Kerja Teknisi Board-Level:** Bursa tiket *self-assign*, bar Scan QR Unit, kerusakan & tindakan baku, SOP Gatekeeper (< 1 ms), Request Part parameter terkunci, Timer Running Test & Interupsi Selesai.
- **Penjualan & Pembelian Multi-Item:** Tambah banyak barang/aksesoris/jasa dalam 1 faktur, Auto-Potong DP live, alokasi ongkir proporsional ke HPP, Split Payment, Piutang Korporat, Void/Retur & Klaim Garansi RMA, cetak A5 Synctech Solution & Export PDF.
- **Master & Keuangan:** 3 Entitas Barang, Kontak Dual-Role (Pelanggan ↔ Pemasok) + QRIS, Kas/Bank/QRIS, Transfer Kas/Bank, Penggajian (`6-201` Gaji, `6-202` Honor, `6-203` Uang Makan), Laba Rugi, Neraca, Arus Kas, Margin Kotor, Buku Jurnal & Audit Log.
- **Software Testing Internal:** Menu **Setting → Uji Sistem (Self-Test)** (`/pengaturan/uji-sistem`) menjalankan seluruh skenario uji & rumus perhitungan di **SQLite in-memory terisolasi** (0 perubahan pada data asli) + Export Laporan Uji PDF.

---

## Perintah Pengembang & Pengujian

```powershell
# Uji backend otomatis (pytest)
cd backend
$env:AUDIT_PRELAUNCH = "false"
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider tests

# Typecheck & build frontend
cd ..\frontend
npx.cmd tsc --noEmit
npm.cmd run build
```

---

## Indeks Dokumentasi (`docs/` & root)

- [AGENTS.md](AGENTS.md) — Pedoman arsitektur, aturan bisnis wajib & *Definition of Done*
- [docs/SynchTech_Solution_Accounting_Manual_Book_v2.0.pdf](docs/SynchTech_Solution_Accounting_Manual_Book_v2.0.pdf) — Manual Book PDF bergambar (14 screenshot + rumus + bukti uji)
- [docs/Manual_Book_SynchTech_v2.0.md](docs/Manual_Book_SynchTech_v2.0.md) — Panduan ringkas Markdown
- [docs/SynchTech_Solution_Accounting_Final_Blueprint_v2.0.pdf](docs/SynchTech_Solution_Accounting_Final_Blueprint_v2.0.pdf) — Blueprint Final v2.0
- [docs/erd.md](docs/erd.md) — Diagram ERD & pengelompokan tabel
- [docs/keputusan/](docs/keputusan/) — Catatan Keputusan Arsitektur (`KEP-001` s/d `KEP-004`)
- [docs/kesalahan-umum.md](docs/kesalahan-umum.md) — Log error nyata & pemecahan masalah
- [docs/glosarium.md](docs/glosarium.md) — Kamus istilah akuntansi & servis
