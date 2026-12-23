# KEP-004: RBAC 5 Role, Mode Audit Prelaunch & Sanitasi Dual-AI Hybrid

- **Status:** Disetujui & Diimplementasikan
- **Konteks:** Aplikasi diakses oleh 5 peran berbeda (Teknisi, Admin/Kasir, SPV, Manager, Owner) serta memanfaatkan AI lokal (Ollama) & Cloud AI (Google Gemini Free Tier). Selama masa uji coba awal (audit), user membutuhkan kemudahan mencoba semua alur operasional tanpa terhambat role.
- **Keputusan:**
  1. RBAC ditegakkan ketat di sisi server (API), bukan hanya menyembunyikan tombol UI.
  2. Mode **Audit Prelaunch** dikendalikan **eksklusif lewat variabel `.env`** (`AUDIT_PRELAUNCH=true/false`) + restart server — **tidak** ada tombol toggle di dalam UI. Saat `true`, `SPV_UP = KASIR_UP` dan `TEKNISI_OR_SPV_UP = ALL_ROLES`, sementara modul Manager/Owner-only (Gaji/Honor, Laba-Rugi bersih, Neraca, CoA, User) tetap terkunci.
  3. Login Kartu QR di workstation bersama **wajib diikuti PIN 4–6 digit**.
  4. Seluruh payload sebelum dikirim ke API Google Gemini wajib melewati `PIISanitizer` (menghapus nama, nomor HP, alamat, email, HPP, dan nominal uang).
- **Konsekuensi:** Wajib mengubah `AUDIT_PRELAUNCH=false` di `backend/.env` dan me-restart server sebelum go-live produksi.
