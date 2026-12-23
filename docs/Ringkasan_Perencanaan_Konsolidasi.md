# Konsolidasi Perencanaan Sistem SynchTech Solution Accounting

Dokumen ini mengimpor seluruh isi, keputusan arsitektur, dan koreksi teknis dari percakapan **`Perencanaan Sistem Synchtech Solution Accounting`** (`8938eb49-ffdb-4696-810c-2a8fede5ac18`).

## Arsip Dokumen Sumber (`docs/`)
- **Blueprint Final (v2.0):** `SynchTech_Solution_Accounting_Final_Blueprint_v2.0.pdf`
- **Arsip Dokumen Perencanaan Asli v1.0 (`arsip_perencanaan_v1/`):**
  - `Dokumen_01_Spesifikasi_Fungsional_Teknis.pdf`
  - `Dokumen_02_SOP_Alur_Kerja.pdf`
  - `Dokumen_03_Arsitektur_Infrastruktur.pdf`
  - `Dokumen_04_Implementasi_Frontend_Sync_Deploy.pdf`

---

## 1. Ringkasan Dokumen 01 — Spesifikasi Fungsional & Teknis
- Penyederhanaan software akuntansi standar (Accurate) untuk UMKM bengkel servis laptop tingkat komponen.
- Pemisahan 3 entitas barang: **Barang Dagang (`Inventory Asset`)**, **Barang Operasional (`Non-Inventory / Expense`: rutin bulanan H-3 & consumables)**, **Barang Servis (`Titipan Pelanggan`, nilai aset Rp 0)**.
- Dropdown Kategori & Merk terkunci (SPV+); Parameter Terkunci khusus sparepart dengan penamaan otomatis baku.
- Siklus terintegrasi: Tanda Terima → Nota DP → PO & Faktur Beli (ongkir masuk HPP) → Faktur Jual (Auto-Potong DP + QR Garansi).
- Ekosistem QR Code & RBAC 5 role (`Teknisi`, `Admin/Kasir`, `SPV`, `Manager`, `Owner`).
- Dual-AI Hybrid: Ollama lokal (`qwen2.5:3b`) untuk keuangan internal + Gemini Cloud tersanitasi untuk referensi diagnosa & komunikasi pelanggan.

## 2. Ringkasan Dokumen 02 — SOP & Alur Kerja End-to-End
- Alur 9 langkah tertutup: Buka Tanda Terima tanpa pilih teknisi → Antrean terbuka → Self-Assign → Diagnosa Board-Level → Request Part / SPV ACC Auto-PO & Auto-QR → Perbaikan & reservasi stok → Running Test QC (+ Interupsi Selesai wajib alasan) → Notifikasi selesai (Email/Telegram/1-Klik WA) → Kasir Auto-Potong DP & Faktur Lunas + QR Garansi.
- Portal publik `/track/{kode_qr_publik}`: tanpa login, token acak, transparan (progres, kelengkapan, estimasi, part terpasang, DP), sembunyikan nama teknisi/HPP & samarkan nomor HP.

## 3. Ringkasan Dokumen 03 — Arsitektur Infrastruktur & Keamanan
- Active-Standby Hybrid: Node 1 (i7-4790, 16 GB RAM, SSD 256 GB, Ubuntu Server 24.04) + Node 2 (Mini Gateway 24/7, 5–15W, min. 4 GB RAM, SSD 128 GB + Mini UPS) + Node 3 (Workstation Klien).
- Zero-Trust Tunneling (`cloudflared` tanpa port forwarding ISP), Argon2id, RBAC server-side, Immutable Audit Log, Backup 3-2-1 (`13:00`, `21:30`, `22:00 WIB` AES-256).

## 4. Ringkasan Dokumen 04 — Frontend, Sinkronisasi & Deployment
- Frontend React (Vite + TypeScript) + Tailwind CSS + Zustand PWA, relative API path `/api/...`.
- Two-Way Delta Sync: UUID v4, Node Prefix (`-PC-`/`-GW-`), mutasi stok append-only, parent-before-child idempoten tiap 15 detik (`sync_worker.py`).
- Caddyfile reverse proxy HTTP internal + failover `lb_policy first` + SPA fallback.
- QR on-the-fly (`io.BytesIO`), cache Gemini, tuning PostgreSQL (`shared_buffers=2GB`).

## 5. Koreksi Final (`v1.0 → v2.0`)
1. ACC Final Request Part oleh SPV+; Admin/Kasir hanya konfirmasi biaya ke pelanggan.
2. Parameter Terkunci di Master Sparepart/Request Part/Kasir (bukan form penerimaan unit).
3. Enum status baku: `MASUK`, `DIKERJAKAN`, `DIAGNOSA`, `MENUNGGU_PART`, `PERBAIKAN`, `RUNNING_TEST`, `SELESAI`, `LUNAS`, `BATAL`.
4. Jadwal tutup buku (`21:00`), snapshot malam (`21:30`), dan backup cloud AES-256 (`22:00`) di Mini Gateway.
5. RAM Mini Gateway minimal 4 GB.
6. `sync_worker.py` kontinu 15 detik dengan error handling & `Caddyfile` HTTP internal + SPA fallback.
7. Validasi SOP deterministik (< 1 ms) di Pydantic & Frontend.
8. Edge cases lengkap: Batal Servis & Refund/Potong DP, Unreserve Part, Split Payment & Piutang Korporat, Klaim Garansi RMA (jasa Rp 0), Login QR Kartu + PIN 4–6 digit, Double-Entry Ledger otomatis seimbang.
