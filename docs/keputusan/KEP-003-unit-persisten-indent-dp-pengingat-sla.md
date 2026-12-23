# KEP-003: Unit Persisten (`DEV-...`), Indent Part Wajib DP, Timeline & Pengingat SLA

- **Status:** Disetujui & Diimplementasikan (diadaptasi dari konsep `service-track-master`)
- **Konteks:** Pelanggan pabrik/langganan sering menyervis unit yang sama bertahun-tahun kemudian; sebagian kasus (mis. keyboard/LCD) tidak perlu meninggalkan unit selama menunggu part; serta bengkel perlu pengingat proaktif agar unit tidak terbengkalai.
- **Keputusan:**
  1. **Unit Persisten (`customer_devices`, `DEV-...`):** Satu stiker QR permanen per unit menyimpan riwayat servis lintas tahun.
  2. **Mode Indent Part (`unit_left_at_shop=False`):** Status awal `MENUNGGU_PART` (tidak masuk bursa teknisi), wajib DP > 0, otomatis masuk antrean PO sebagai `CUSTOMER_CONFIRMED`; masuk bursa setelah tombol `Unit Tiba`.
  3. **Tenggat Estimasi (`estimated_due_at`):** Durasi Hari/Minggu/Bulan dikonversi ke tanggal target pukul **`23:59:59`** (agar unit berestimasi hari ini baru dianggap terlambat setelah hari berakhir).
  4. **Timeline Kronologis (`ticket_status_histories`):** Append-only, tercatat dalam transaksi yang sama dengan setiap perubahan status.
  5. **Pengingat 3-Kategori (`reminder_service.py`):** `BELUM_DIGARAP` (`MASUK`), `TERLAMBAT` (aktif lewat `estimated_due_at`), `BELUM_DIAMBIL` (`SELESAI` > 7 hari).
  6. **Pembedaan Nilai Biaya Kosong vs Gratis:** `Rp 0` pada tiket `GARANSI_RMA` aktif ditampilkan eksplisit sebagai *Gratis Garansi*, sedangkan estimasi awal Rp 0 pada tiket reguler ditampilkan sebagai *Belum ditentukan (menunggu diagnosa)*.
- **Konsekuensi:** Menambah tabel `ticket_status_histories` (terdaftar di `SYNC_MODEL_ORDER` & `APPEND_ONLY_TABLES`) serta migrasi ringan SQLite idempoten di `ensure_sqlite_schema_upgrades()`.
