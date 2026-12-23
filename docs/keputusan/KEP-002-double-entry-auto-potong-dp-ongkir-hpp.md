# KEP-002: Double-Entry Otomatis, Auto-Potong DP & Alokasi Ongkir Proporsional

- **Status:** Disetujui & Diimplementasikan
- **Konteks:** Transaksi servis & penjualan sparepart membutuhkan pembukuan akurat layaknya Accurate 5 tanpa mengharuskan kasir paham debit/kredit manual.
- **Keputusan:**
  1. Setiap dokumen sah otomatis membentuk jurnal seimbang (`SUM(debit) == SUM(credit) > 0`).
  2. Nota DP dicatat ke **Uang Muka Pelanggan (`2-201`)**, bukan pendapatan langsung; otomatis memotong tagihan saat Faktur Jual diterbitkan.
  3. Ongkir pembelian barang dagang dialokasikan **proporsional berdasarkan subtotal baris** dan dikapitalisasi ke HPP (`Moving Average`); baris terakhir menyerap sisa pembulatan rupiah.
  4. Koreksi transaksi hanya melalui **Void / Retur** dengan jurnal pembalik penuh (dilarang hapus permanen).
- **Alasan:** Menjamin Neraca selalu seimbang, nilai persediaan mencerminkan biaya riil sampai gudang, dan riwayat audit tidak pernah hilang.
- **Konsekuensi:** Semua nominal disimpan sebagai `NUMERIC(15,2)` / `Decimal`; `payment_splits` wajib tepat sama dengan `net_payable_amount` (`gt=0` per baris split).
