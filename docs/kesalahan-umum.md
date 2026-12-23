# Catatan Kesalahan Umum & Pemecahan Masalah

Kumpulan kendala nyata yang ditemui selama pengembangan **SynchTech Solution Accounting**, penyebab, serta solusinya (format terinspirasi `service-track-master`).

---

### `npm.cmd run build` menghasilkan exit code 1 di PowerShell saat di-pipe dengan `2>&1`
- **Gejala:** Vite selesai membangun bundle (`✓ built in 3.9s`), tetapi PowerShell menganggap perintah gagal (`NativeCommandError`).
- **Penyebab:** Vite menulis peringatan *chunk size > 500 kB* (akibat library `jsPDF`) ke `stderr`, yang dibungkus PowerShell 5.1 sebagai error ketika di-pipe melalui `2>&1 | Select-Object`.
- **Solusi:** Jalankan `npm.cmd run build` langsung tanpa mem-pipe `stderr` ke cmdlet PowerShell, dan periksa `$LASTEXITCODE`.
- **Pelajaran:** Jangan mencampur warning `stderr` dengan kegagalan exit code di PowerShell 5.1.

### Perintah `&&` / `||` gagal di Windows PowerShell 5.1
- **Gejala:** `ParserError: The token '&&' is not a valid statement separator in this version.`
- **Penyebab:** Windows PowerShell 5.1 belum mendukung operator chaining `&&` atau `||` seperti Bash/PowerShell 7+.
- **Solusi:** Gunakan `;` dan periksa `$LASTEXITCODE` (mis. `npx.cmd tsc --noEmit; if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }; npm.cmd run build`).
- **Pelajaran:** Selalu sesuaikan skrip peluncur (`.ps1`/`.bat`) dengan sintaks Windows PowerShell 5.1.

### `sync_worker.py` hanya menyinkronkan data sekali saat PC Utama baru menyala
- **Gejala:** Data transaksi siang hari tidak tereplikasi ke Mini Gateway hingga PC Utama restart.
- **Penyebab:** Pada rancangan awal Dokumen 04, `sinkronisasi_dua_arah()` berada di dalam blok `if not self.pc_online:` dan belum memiliki `try/except`.
- **Solusi:** Pindahkan panggilan `sinkronisasi_dua_arah()` keluar dari blok transisi sehingga berjalan kontinu setiap 15 detik selama PC online, lengkap dengan `raise_for_status()` dan logging error.
- **Pelajaran:** Pisahkan logika *transisi state* (logging online/offline) dari logika *polling periodik*.

### Konflik sertifikat SSL Let's Encrypt & 404 SPA pada `Caddyfile`
- **Gejala:** Caddy gagal start saat port 80/443 router ISP ditutup; refresh browser di `/penjualan/daftar` mengembalikan 404.
- **Penyebab:** Nama domain publik langsung dipasang di Caddy (memicu ACME) dan `try_files` hanya ditaruh di `/track/*`.
- **Solusi:** Gunakan HTTP internal (`http://:80, http://synchtech.local`) karena TLS ditangani `cloudflared`, dan pasang `try_files {path} /index.html` untuk semua rute non-`/api/*`.
- **Pelajaran:** Saat memakai Zero-Trust Tunnel, biarkan terminasi TLS di edge tunnel dan pastikan SPA fallback berlaku global.

### Error `422` saat checkout Faktur Jual dengan `Net Payable == Rp 0`
- **Gejala:** Checkout ditolak oleh Pydantic saat sisa tagihan Rp 0 (lunas tertutup DP atau diskon penuh).
- **Penyebab:** `PaymentSplitInput.amount` mewajibkan `gt=0`, sementara frontend sempat mengirim baris split bernilai `"0"`.
- **Solusi:** Di `PenjualanPage.tsx`, filter `splits.filter((s) => Number(s.amount || 0) > 0)` sebelum dikirim ke backend.
- **Pelajaran:** Sinkronkan aturan validasi frontend dan kontrak Pydantic backend pada kasus batas (Rp 0).

### `PRAGMA foreign_keys` kembali `0` saat membuka SQLite dari alat eksternal
- **Gejala:** Pemeriksaan manual `sqlite3 dev.db "PRAGMA foreign_keys;"` menampilkan `0`.
- **Penyebab:** Pengaturan `PRAGMA foreign_keys` berlaku per koneksi, bukan tersimpan di file database.
- **Solusi:** Aplikasi sudah menyalakannya otomatis di event `connect` pada `create_db_engine()` (`backend/app/core/database.py`). Saat query manual via CLI, jalankan `PRAGMA foreign_keys = ON;` lebih dahulu.

### Warning `StarletteDeprecationWarning` saat menjalankan `pytest`
- **Gejala:** `19 passed, 1 warning` terkait `httpx` pada `fastapi/testclient.py`.
- **Penyebab:** Peringatan upstream dari dependensi `starlette`/`fastapi`, bukan dari kode aplikasi.
- **Solusi:** Aman diabaikan selama semua test tetap lulus (`0 failed`).
