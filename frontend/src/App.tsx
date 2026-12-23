import { useEffect } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { healthApi } from "./services/endpoints";
import { useAuditStore } from "./stores/auditStore";
import type { UserRole } from "./types/api";
import { ProtectedRoute } from "./components/ProtectedRoute";
import { AkunBankPage } from "./pages/AkunBankPage";
import { BarangJasaPage } from "./pages/BarangJasaPage";
import { DashboardPage } from "./pages/DashboardPage";
import { DesainFakturPage } from "./pages/DesainFakturPage";
import { KontakPage } from "./pages/KontakPage";
import { LaporanPage } from "./pages/LaporanPage";
import { LoginPage } from "./pages/LoginPage";
import { PembelianPage } from "./pages/PembelianPage";
import { PengaturanPage } from "./pages/PengaturanPage";
import { PenggajianPage } from "./pages/PenggajianPage";
import { PengingatPage } from "./pages/PengingatPage";
import { PenjualanPage } from "./pages/PenjualanPage";
import { PublicTrackingPage } from "./pages/PublicTrackingPage";
import { SelfTestPage } from "./pages/SelfTestPage";
import { TandaTerimaPage } from "./pages/TandaTerimaPage";
import { TeknisiPage } from "./pages/TeknisiPage";
import { useAppSettingsStore } from "./stores/appSettingsStore";
import { getRoleHomePath, useAuthStore } from "./stores/authStore";

function ThemeSync() {
  const { themeAccent, density, fontScale } = useAppSettingsStore();
  useEffect(() => {
    const root = document.documentElement;
    root.setAttribute("data-theme", themeAccent);
    root.setAttribute("data-font", fontScale);
    root.classList.toggle("ui-compact", density === "compact");
  }, [themeAccent, density, fontScale]);
  return null;
}

function RootRedirect() {
  const { token, user } = useAuthStore();
  if (!token || !user) return <Navigate to="/login" replace />;
  return <Navigate to={getRoleHomePath(user.role)} replace />;
}

const KASIR_UP = ["ADMIN_KASIR", "SPV", "MANAGER", "OWNER"] as const;
const SPV_UP = ["SPV", "MANAGER", "OWNER"] as const;
const MANAGER_UP = ["MANAGER", "OWNER"] as const;

export default function App() {
  const setAuditMode = useAuditStore((s) => s.setAuditMode);
  useEffect(() => {
    healthApi
      .check()
      .then((h) => setAuditMode(!!h.audit_prelaunch))
      .catch(() => setAuditMode(false));
  }, [setAuditMode]);
  // Proteksi route selalu menampilkan hak akses riil sesuai role yang sedang dipilih
  const spvUp: UserRole[] = [...SPV_UP];

  return (
    <BrowserRouter>
      <ThemeSync />
      <Routes>
        <Route path="/" element={<RootRedirect />} />
        <Route path="/login" element={<LoginPage />} />
        <Route path="/track/:token" element={<PublicTrackingPage />} />

        <Route path="/dashboard" element={<ProtectedRoute allowedRoles={[...KASIR_UP]}><DashboardPage /></ProtectedRoute>} />

        {/* Servis / Tanda Terima Barang */}
        <Route path="/servis/tanda-terima" element={<ProtectedRoute allowedRoles={[...KASIR_UP]}><TandaTerimaPage mode="active" /></ProtectedRoute>} />
        <Route path="/servis/pengingat" element={<ProtectedRoute allowedRoles={["TEKNISI", ...KASIR_UP]}><PengingatPage /></ProtectedRoute>} />
        <Route path="/servis/history" element={<ProtectedRoute allowedRoles={[...KASIR_UP]}><TandaTerimaPage mode="history" /></ProtectedRoute>} />
        <Route path="/servis/baru" element={<ProtectedRoute allowedRoles={[...KASIR_UP]}><TandaTerimaPage mode="new" /></ProtectedRoute>} />
        <Route path="/teknisi" element={<ProtectedRoute allowedRoles={["TEKNISI", ...spvUp]}><TeknisiPage /></ProtectedRoute>} />

        {/* Penjualan */}
        <Route path="/penjualan" element={<Navigate to="/penjualan/daftar" replace />} />
        <Route path="/penjualan/daftar" element={<ProtectedRoute allowedRoles={[...KASIR_UP]}><PenjualanPage view="daftar" /></ProtectedRoute>} />
        <Route path="/penjualan/baru" element={<ProtectedRoute allowedRoles={[...KASIR_UP]}><PenjualanPage view="baru" /></ProtectedRoute>} />
        <Route path="/penjualan/uang-muka" element={<ProtectedRoute allowedRoles={[...KASIR_UP]}><PenjualanPage view="uang-muka" /></ProtectedRoute>} />
        <Route path="/penjualan/retur-garansi" element={<ProtectedRoute allowedRoles={[...KASIR_UP]}><PenjualanPage view="retur-garansi" /></ProtectedRoute>} />

        {/* Pembelian */}
        <Route path="/pembelian" element={<Navigate to="/pembelian/daftar" replace />} />
        <Route path="/pembelian/daftar" element={<ProtectedRoute allowedRoles={[...KASIR_UP]}><PembelianPage view="daftar" /></ProtectedRoute>} />
        <Route path="/pembelian/baru" element={<ProtectedRoute allowedRoles={[...KASIR_UP]}><PembelianPage view="baru" /></ProtectedRoute>} />
        <Route path="/pembelian/po" element={<ProtectedRoute allowedRoles={[...KASIR_UP]}><PembelianPage view="po" /></ProtectedRoute>} />
        <Route path="/pembelian/retur" element={<ProtectedRoute allowedRoles={[...KASIR_UP]}><PembelianPage view="retur" /></ProtectedRoute>} />

        {/* Pelanggan & Pemasok (terpadu dual-role) */}
        <Route path="/kontak" element={<Navigate to="/kontak/semua" replace />} />
        <Route path="/kontak/semua" element={<ProtectedRoute allowedRoles={[...KASIR_UP]}><KontakPage filterRole="all" /></ProtectedRoute>} />
        <Route path="/kontak/pelanggan" element={<ProtectedRoute allowedRoles={[...KASIR_UP]}><KontakPage filterRole="customer" /></ProtectedRoute>} />
        <Route path="/kontak/pemasok" element={<ProtectedRoute allowedRoles={[...KASIR_UP]}><KontakPage filterRole="supplier" /></ProtectedRoute>} />

        {/* Barang & Jasa */}
        <Route path="/barang-jasa" element={<Navigate to="/barang-jasa/daftar" replace />} />
        <Route path="/barang-jasa/daftar" element={<ProtectedRoute allowedRoles={[...KASIR_UP]}><BarangJasaPage view="daftar" /></ProtectedRoute>} />
        <Route path="/barang-jasa/kategori-merk" element={<ProtectedRoute allowedRoles={[...KASIR_UP]}><BarangJasaPage view="kategori-merk" /></ProtectedRoute>} />
        <Route path="/barang-jasa/opname" element={<ProtectedRoute allowedRoles={spvUp}><BarangJasaPage view="opname" /></ProtectedRoute>} />

        {/* Akun & Bank */}
        <Route path="/akun-bank" element={<Navigate to="/akun-bank/kas-bank" replace />} />
        <Route path="/akun-bank/kas-bank" element={<ProtectedRoute allowedRoles={[...KASIR_UP]}><AkunBankPage view="kas-bank" /></ProtectedRoute>} />
        <Route path="/akun-bank/transfer" element={<ProtectedRoute allowedRoles={[...MANAGER_UP]}><AkunBankPage view="transfer" /></ProtectedRoute>} />
        <Route path="/akun-bank/penggajian" element={<ProtectedRoute allowedRoles={[...KASIR_UP]}><PenggajianPage /></ProtectedRoute>} />
        <Route path="/akun-bank/coa" element={<ProtectedRoute allowedRoles={[...KASIR_UP]}><AkunBankPage view="coa" /></ProtectedRoute>} />

        {/* Laporan */}
        <Route path="/laporan" element={<Navigate to="/laporan/jurnal-audit" replace />} />
        <Route path="/laporan/laba-rugi" element={<ProtectedRoute allowedRoles={["OWNER"]}><LaporanPage view="laba-rugi" /></ProtectedRoute>} />
        <Route path="/laporan/neraca" element={<ProtectedRoute allowedRoles={["OWNER"]}><LaporanPage view="neraca" /></ProtectedRoute>} />
        <Route path="/laporan/arus-kas" element={<ProtectedRoute allowedRoles={["OWNER"]}><LaporanPage view="arus-kas" /></ProtectedRoute>} />
        <Route path="/laporan/margin-kotor" element={<ProtectedRoute allowedRoles={[...MANAGER_UP]}><LaporanPage view="margin-kotor" /></ProtectedRoute>} />
        <Route path="/laporan/jurnal-audit" element={<ProtectedRoute allowedRoles={spvUp}><LaporanPage view="jurnal-audit" /></ProtectedRoute>} />

        {/* Setting (Perusahaan, Tampilan, Desain Faktur, Pengguna, AI) */}
        <Route path="/pengaturan" element={<Navigate to="/pengaturan/perusahaan" replace />} />
        <Route path="/pengaturan/perusahaan" element={<ProtectedRoute allowedRoles={[...KASIR_UP]}><PengaturanPage view="perusahaan" /></ProtectedRoute>} />
        <Route path="/pengaturan/tampilan" element={<ProtectedRoute allowedRoles={["TEKNISI", ...KASIR_UP]}><PengaturanPage view="tampilan" /></ProtectedRoute>} />
        <Route path="/pengaturan/desain-faktur" element={<ProtectedRoute allowedRoles={[...KASIR_UP]}><DesainFakturPage /></ProtectedRoute>} />
        <Route path="/pengaturan/pengguna" element={<ProtectedRoute allowedRoles={["OWNER"]}><PengaturanPage view="pengguna" /></ProtectedRoute>} />
        <Route path="/pengaturan/ai" element={<ProtectedRoute allowedRoles={["OWNER"]}><PengaturanPage view="ai" /></ProtectedRoute>} />
        <Route path="/pengaturan/uji-sistem" element={<ProtectedRoute allowedRoles={spvUp}><SelfTestPage /></ProtectedRoute>} />

        {/* Redirect kompatibel */}
        <Route path="/retur-garansi" element={<Navigate to="/penjualan/retur-garansi" replace />} />
        <Route path="/admin" element={<Navigate to="/dashboard" replace />} />
        <Route path="/spv" element={<Navigate to="/dashboard" replace />} />
        <Route path="/manager" element={<Navigate to="/dashboard" replace />} />
        <Route path="/owner" element={<Navigate to="/dashboard" replace />} />
        <Route path="*" element={<RootRedirect />} />
      </Routes>
    </BrowserRouter>
  );
}
