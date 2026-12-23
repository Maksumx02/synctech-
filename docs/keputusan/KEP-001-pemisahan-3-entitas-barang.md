# KEP-001: Pemisahan 3 Entitas Barang & Parameter Terkunci

- **Status:** Disetujui & Diimplementasikan
- **Konteks:** Pada aplikasi akuntansi korporat, barang dagang, bahan habis pakai (timah/fluks), dan unit titipan pelanggan sering bercampur sehingga mengacaukan nilai neraca dan menyulitkan staf pemula membedakan harga *belum pasang* vs *sudah pasang*.
- **Pilihan yang dipertimbangkan:**
  1. Satu kategori barang umum tanpa pembeda tipe aset.
  2. Pemisahan tegas 3 entitas (`BARANG_DAGANG`, `BARANG_OPERASIONAL`, `BARANG_SERVIS`) + parameter terkunci khusus kategori sparepart.
- **Keputusan:** Pilihan 2.
- **Alasan:**
  - Laptop titipan pelanggan bernilai aset **Rp 0** di neraca toko.
  - Consumables/rutin bulanan langsung menjadi **Beban Operasional** tanpa mengotori stok gudang.
  - Parameter terkunci (`Sudah Pasang/Belum Pasang`, `+Backlit/Non-Backlit`) mencegah salah harga & duplikasi nama.
- **Konsekuensi:**
  - Pembelian memvalidasi kesesuaian `invoice_type` terhadap `entity_type` barang.
  - Format nama barang otomatis: `[Kategori] + [Merk] + [Seri/Spek] + [Param 1] + [Param 2]`.
