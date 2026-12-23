# Manual Book Resmi — SynchTech Solution Accounting v2.0

> Versi PDF lengkap bergambar (14 screenshot asli + bukti uji 11/11 LULUS):
> [SynchTech_Solution_Accounting_Manual_Book_v2.0.pdf](file:///C:/Users/User/.gemini/antigravity/scratch/synchtech-accounting/docs/SynchTech_Solution_Accounting_Manual_Book_v2.0.pdf)

## 1. Alamat Aplikasi & Akun Uji
- **URL Lokal:** `http://127.0.0.1:8000`
- **Owner:** `owner` / `Owner@2026!ChangeMe`
- **Manager:** `manager` / `Manager@2026!ChangeMe`
- **SPV:** `spv` / `Spv@2026!ChangeMe`
- **Admin / Kasir:** `kasir` / `Kasir@2026!ChangeMe`
- **Teknisi:** `teknisi1` / `Teknisi1@2026!ChangeMe`
- **Mode saat ini:** `AUDIT_PRELAUNCH=true` di `backend/.env`

## 2. Daftar Modul Utama
1. **Dashboard** — Overview KPI (Servis Aktif, Belum Dikerjakan, Utang Pembelian, Saldo Kas & Bank / Stok Menipis, Laba Bersih) + pintasan cepat `+ Tanda Terima Baru`, `+ Penjualan Baru`, `+ Pembelian Baru`.
2. **Servis** — Tanda Terima Barang (Unit Ditinggal vs Mode Indent Part Wajib DP, unit persisten `DEV-...`, durasi auto-convert Hari/Minggu/Bulan, estimasi Global vs Rinci), History Barang Servis, dan Lembar Kerja Teknisi (scan QR unit, kerusakan & tindakan baku, SOP Gatekeeper, Request Part parameter terkunci, timer Running Test, Interupsi Selesai).
3. **Penjualan (Multi-Item)** — Klik **`+ Tambah Barang / Jasa`** (mode Barang Langsung) atau **`+ Tambah Barang / Aksesoris`** (mode Tanda Terima Barang) untuk menambahkan banyak barang dalam 1 faktur. Preview Auto-Potong DP live, Split Payment, Piutang Korporat, Cetak Faktur A5 / Export PDF, 1-Klik WA, Retur & Garansi RMA.
4. **Pembelian (Multi-Item)** — Klik **`+ Tambah Barang / Item`** untuk menambahkan banyak barang dalam 1 faktur. Preview alokasi ongkir proporsional ke HPP tiap baris, Beli Tempo (Hutang Usaha), Jadwal Rutin H-3, PO → Cetak Stiker QR Barang (`30×20mm`) → **`Terima Barang → Faktur Beli`**.
5. **Barang & Jasa** — Pemisahan 3 entitas (`Barang Dagang`, `Barang Operasional`, `Barang Servis / Jasa`), SKU & QR otomatis, Parameter Terkunci, Penyesuaian Stok (Opname).
6. **Pelanggan & Pemasok** — Kontak dual-role terpadu (Pelanggan ↔ Pemasok tanpa duplikasi), ID terkunci otomatis & QRIS.
7. **Akun & Bank** — Kas Tunai, Rekening Bank, QRIS Bank, QRIS DANA/E-Wallet, Transfer Kas/Bank, CoA, serta Penggajian (`6-201` Gaji, `6-202` Honor, `6-203` Uang Makan).
8. **Laporan** — Laba Rugi, Neraca, Arus Kas, Margin Kotor, Buku Jurnal & Audit Log (+ Export CSV/PDF/Cetak).
9. **Setting** — Perusahaan, Tampilan, Desain Faktur, Pengguna, Asisten AI, dan **Uji Sistem (`Self-Test`)**.

## 3. Referensi Rumus Perhitungan
- **Alokasi Ongkir Proporsional:** `Ongkir_i = Ongkir_Total × (Subtotal_i / Subtotal_Total)` (baris terakhir menyerap sisa pembulatan)
- **HPP Efektif per Unit:** `HPP_i = (Subtotal_i + Ongkir_i) / Qty_i`
- **HPP Moving Average:** `(Stok_Lama × HPP_Lama + Subtotal_i + Ongkir_i) / (Stok_Lama + Qty_i)`
- **Tagihan Penjualan:** `Grand_Total = Jasa + Sparepart_Terpasang + Barang_Ekstra - Diskon`
- **Auto-Potong DP:** `Net_Payable = Grand_Total - SUM(Nota_DP_Aktif)`
- **Batal Servis DP:** `Refund_Kas + Biaya_Cek == Saldo_DP_Aktif`
- **Laba Bersih:** `Pendapatan - HPP - Beban_Operasional (6-101, 6-201..6-203)`
- **Persamaan Neraca:** `Total_Aset == Total_Liabilitas + Total_Ekuitas + Laba_Periode_Berjalan`

## 4. Cara Menjalankan Software Testing Internal (`Uji Sistem`)
1. Buka aplikasi di `http://127.0.0.1:8000` dan login (`owner` / `spv` / atau `kasir` saat mode audit prelaunch).
2. Buka menu **Setting → Uji Sistem (Self-Test)** (`/pengaturan/uji-sistem`).
3. Klik **`Jalankan Uji Semua Fungsi & Perhitungan`**.
4. Sistem mengeksekusi 11 skenario (`ST-01` s/d `ST-11`) di **SQLite in-memory terisolasi** (data toko asli 100% aman) dan menampilkan hasil `11/11 LULUS` lengkap dengan tombol **Export Laporan Uji (PDF)**.
