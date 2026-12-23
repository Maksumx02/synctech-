# Glosarium Istilah — SynchTech Solution Accounting

Daftar istilah teknis, akuntansi, dan operasional bengkel urut abjad.

- **ADR / KEP (Keputusan Arsitektur):** Dokumen singkat di `docs/keputusan/` yang mencatat konteks, opsi, keputusan, alasan, dan konsekuensi sebuah keputusan teknis.
- **Append-Only:** Pola tabel yang hanya menerima penambahan baris baru tanpa ubah/hapus (contoh: `audit_logs`, `stock_movements`, `ticket_status_histories`).
- **Auto-Potong DP:** Mekanisme kasir yang otomatis menarik saldo Nota DP aktif untuk mengurangi total tagihan Faktur Jual dan memindahkan akun `2-201 Uang Muka Pelanggan` ke pendapatan.
- **Bursa Tiket (Open Pool):** Daftar Tanda Terima berstatus `MASUK` yang belum diklaim oleh teknisi mana pun.
- **CoA (Chart of Accounts):** Daftar akun perkiraan buku besar (`1-xxx` Aset, `2-xxx` Liabilitas, `3-xxx` Ekuitas, `4-xxx` Pendapatan, `5-xxx` HPP, `6-xxx` Beban).
- **Consumables:** Barang operasional habis pakai (timah, fluks, thermal paste, cairan pembersih) yang langsung dicatat sebagai Beban Operasional saat dibeli.
- **Double-Entry Ledger:** Pembukuan berpasangan di mana setiap transaksi wajib memiliki `SUM(Debit) == SUM(Kredit)`.
- **Dual-Role Kontak:** Satu identitas kontak yang bisa berperan sebagai Pelanggan sekaligus Pemasok tanpa duplikasi data.
- **HPP (Harga Pokok Penjualan):** Biaya perolehan riil barang dagang (harga beli + alokasi ongkir proporsional), dihitung menggunakan metode *Moving Average*.
- **Indent Part:** Mode penerimaan order di mana unit pelanggan **tidak ditinggal di toko** sambil menunggu sparepart datang; wajib disertai DP dan masuk status `MENUNGGU_PART`.
- **Interupsi Selesai:** Penyelesaian darurat sebelum durasi `RUNNING_TEST` tuntas atas permintaan pelanggan mendesak; wajib alasan tertulis yang masuk Audit Log & Faktur.
- **Node Prefix (`PC-` / `GW-`):** Awalan kode dokumen yang menandakan server pembuat (`PC Server Utama` atau `Mini Gateway 24/7`) guna mencegah tabrakan nomor saat sinkronisasi.
- **PII Sanitizer:** Filter otomatis sebelum prompt dikirim ke Google Gemini AI untuk menghapus nama, nomor HP, alamat, email, HPP, dan nominal uang.
- **RBAC (Role-Based Access Control):** Pembatasan hak akses fitur & data di sisi server untuk 5 role (`TEKNISI`, `ADMIN_KASIR`, `SPV`, `MANAGER`, `OWNER`).
- **RMA (Return Merchandise Authorization / Klaim Garansi):** Tiket lanjutan yang mereferensi Faktur Jual asal; biaya jasa otomatis Rp 0 bila masih dalam masa garansi.
- **Self-Test (`Uji Sistem`):** Modul software testing internal di `Setting -> Uji Sistem` yang menjalankan seluruh skenario uji di database SQLite in-memory terisolasi.
- **SLA (Service Level Agreement):** Batas waktu pengerjaan berdasarkan `estimated_duration` / `estimated_due_at` yang memicu pengingat **`TERLAMBAT`**.
- **SOP Gatekeeper:** Validasi deterministik (< 1 ms) yang menolak transisi status `RUNNING_TEST` bila parameter diagnosa board-level belum lengkap.
- **Split Payment:** Pelunasan 1 Faktur Jual menggunakan kombinasi lebih dari satu metode pembayaran (mis. Tunai + QRIS atau sebagian Piutang Korporat).
- **Unit Persisten (`DEV-...`):** Identitas perangkat pelanggan dengan stiker QR permanen untuk melacak riwayat servis berulang lintas tahun.
