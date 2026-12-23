import { useEffect, useState, type ReactNode } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import {
  Activity,
  BarChart3,
  Bell,
  Boxes,
  ChevronDown,
  ClipboardList,
  Landmark,
  LayoutDashboard,
  LogOut,
  Menu,
  Settings,
  ShoppingBag,
  ShoppingCart,
  Users,
  X,
} from "lucide-react";
import { authApi, healthApi, ticketsApi } from "../services/endpoints";
import { useAppSettingsStore } from "../stores/appSettingsStore";
import { useAuditStore } from "../stores/auditStore";
import { getRoleHomePath, useAuthStore } from "../stores/authStore";
import { useInvoiceTemplateStore } from "../stores/invoiceTemplateStore";
import type { HealthResponse, ReminderSummary, UserRole } from "../types/api";
import { ROLE_LABELS } from "../utils/format";

interface SubMenuItem {
  to: string;
  label: string;
  roles: UserRole[];
}

interface MenuGroup {
  id: string;
  label: string;
  icon: typeof LayoutDashboard;
  roles: UserRole[];
  to?: string;
  children?: SubMenuItem[];
}

const KASIR_UP: UserRole[] = ["ADMIN_KASIR", "SPV", "MANAGER", "OWNER"];
const SPV_UP: UserRole[] = ["SPV", "MANAGER", "OWNER"];
const MANAGER_UP: UserRole[] = ["MANAGER", "OWNER"];
const OWNER_ONLY: UserRole[] = ["OWNER"];

const MENU_GROUPS: MenuGroup[] = [
  { id: "dashboard", label: "Dashboard", icon: LayoutDashboard, roles: KASIR_UP, to: "/dashboard" },
  {
    id: "servis",
    label: "Servis",
    icon: ClipboardList,
    roles: ["TEKNISI", ...KASIR_UP],
    children: [
      { to: "/servis/tanda-terima", label: "Tanda Terima Barang", roles: KASIR_UP },
      { to: "/servis/pengingat", label: "Pengingat Servis", roles: ["TEKNISI", ...KASIR_UP] },
      { to: "/servis/history", label: "History Barang Servis", roles: KASIR_UP },
      { to: "/teknisi", label: "Lembar Kerja Teknisi", roles: ["TEKNISI", ...SPV_UP] },
    ],
  },
  {
    id: "penjualan",
    label: "Penjualan",
    icon: ShoppingCart,
    roles: KASIR_UP,
    children: [
      { to: "/penjualan/daftar", label: "Daftar Penjualan", roles: KASIR_UP },
      { to: "/penjualan/uang-muka", label: "Uang Muka (DP)", roles: KASIR_UP },
      { to: "/penjualan/retur-garansi", label: "Retur Penjualan & Garansi", roles: KASIR_UP },
    ],
  },
  {
    id: "pembelian",
    label: "Pembelian",
    icon: ShoppingBag,
    roles: KASIR_UP,
    children: [
      { to: "/pembelian/daftar", label: "Daftar Pembelian", roles: KASIR_UP },
      { to: "/pembelian/po", label: "Pesanan Pembelian (PO)", roles: KASIR_UP },
      { to: "/pembelian/retur", label: "Retur & Garansi Pemasok", roles: KASIR_UP },
    ],
  },
  {
    id: "kontak",
    label: "Pelanggan & Pemasok",
    icon: Users,
    roles: KASIR_UP,
    children: [
      { to: "/kontak/semua", label: "Semua Kontak", roles: KASIR_UP },
      { to: "/kontak/pelanggan", label: "Daftar Pelanggan", roles: KASIR_UP },
      { to: "/kontak/pemasok", label: "Daftar Pemasok", roles: KASIR_UP },
    ],
  },
  {
    id: "barang",
    label: "Barang & Jasa",
    icon: Boxes,
    roles: KASIR_UP,
    children: [
      { to: "/barang-jasa/daftar", label: "Daftar Barang & Jasa", roles: KASIR_UP },
      { to: "/barang-jasa/kategori-merk", label: "Kategori & Merk", roles: KASIR_UP },
      { to: "/barang-jasa/opname", label: "Penyesuaian Stok", roles: SPV_UP },
    ],
  },
  {
    id: "akun",
    label: "Akun & Bank",
    icon: Landmark,
    roles: KASIR_UP,
    children: [
      { to: "/akun-bank/kas-bank", label: "Kas & Bank", roles: KASIR_UP },
      { to: "/akun-bank/transfer", label: "Transfer Kas/Bank", roles: MANAGER_UP },
      { to: "/akun-bank/penggajian", label: "Gaji, Honor & Uang Makan", roles: KASIR_UP },
      { to: "/akun-bank/coa", label: "Daftar Akun (CoA)", roles: KASIR_UP },
    ],
  },
  {
    id: "laporan",
    label: "Laporan",
    icon: BarChart3,
    roles: SPV_UP,
    children: [
      { to: "/laporan/laba-rugi", label: "Laba Rugi", roles: OWNER_ONLY },
      { to: "/laporan/neraca", label: "Neraca", roles: OWNER_ONLY },
      { to: "/laporan/arus-kas", label: "Arus Kas", roles: OWNER_ONLY },
      { to: "/laporan/margin-kotor", label: "Margin Kotor", roles: MANAGER_UP },
      { to: "/laporan/jurnal-audit", label: "Buku Jurnal & Audit", roles: SPV_UP },
    ],
  },
  {
    id: "pengaturan",
    label: "Setting",
    icon: Settings,
    roles: ["TEKNISI", ...KASIR_UP],
    children: [
      { to: "/pengaturan/perusahaan", label: "Perusahaan", roles: KASIR_UP },
      { to: "/pengaturan/tampilan", label: "Tampilan", roles: ["TEKNISI", ...KASIR_UP] },
      { to: "/pengaturan/desain-faktur", label: "Desain Faktur", roles: KASIR_UP },
      { to: "/pengaturan/pengguna", label: "Pengguna", roles: OWNER_ONLY },
      { to: "/pengaturan/ai", label: "Asisten AI", roles: OWNER_ONLY },
      { to: "/pengaturan/uji-sistem", label: "Uji Sistem (Self-Test)", roles: SPV_UP },
    ],
  },
];

const AUDIT_ROLE_BUTTONS: Array<{ role: UserRole; label: string }> = [
  { role: "OWNER", label: "Owner" },
  { role: "MANAGER", label: "Manager" },
  { role: "SPV", label: "SPV" },
  { role: "ADMIN_KASIR", label: "Admin / Kasir" },
  { role: "TEKNISI", label: "Teknisi" },
];

export function AppShell({
  title,
  subtitle,
  children,
}: {
  title: string;
  subtitle?: string;
  children: ReactNode;
}) {
  const { user, setAuth, logout } = useAuthStore();
  const companyName = useInvoiceTemplateStore((s) => s.companyName);
  const companyLogo = useInvoiceTemplateStore((s) => s.companyLogoDataUrl);
  const sidebarCompact = useAppSettingsStore((s) => s.sidebarCompact);
  const auditMode = useAuditStore((s) => s.auditMode);
  const location = useLocation();
  const navigate = useNavigate();
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [reminders, setReminders] = useState<ReminderSummary | null>(null);
  const [bannerDismissed, setBannerDismissed] = useState(false);
  const [switchingRole, setSwitchingRole] = useState<UserRole | null>(null);
  const [drawerOpen, setDrawerOpen] = useState(false);

  const findActiveGroupId = () => {
    for (const g of MENU_GROUPS) {
      if (g.children?.some((c) => location.pathname.startsWith(c.to))) return g.id;
    }
    return "penjualan";
  };
  const [openGroups, setOpenGroups] = useState<Record<string, boolean>>(() => ({
    [findActiveGroupId()]: true,
  }));

  useEffect(() => {
    const activeId = findActiveGroupId();
    setOpenGroups((prev) => (prev[activeId] ? prev : { ...prev, [activeId]: true }));
  }, [location.pathname]);

  useEffect(() => {
    let active = true;
    const poll = () => {
      healthApi
        .check()
        .then((res) => {
          if (active) setHealth(res);
        })
        .catch(() => {
          if (active) setHealth(null);
        });
    };
    poll();
    const timer = window.setInterval(poll, 30000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, []);

  useEffect(() => {
    if (!user) return;
    let active = true;
    const loadReminders = () => {
      ticketsApi
        .getReminders()
        .then((res) => {
          if (active) setReminders(res);
        })
        .catch(() => {
          if (active) setReminders(null);
        });
    };
    loadReminders();
    const timer = window.setInterval(loadReminders, 300000);
    const onRefresh = () => loadReminders();
    window.addEventListener("synchtech:reminders-refresh", onRefresh);
    return () => {
      active = false;
      window.clearInterval(timer);
      window.removeEventListener("synchtech:reminders-refresh", onRefresh);
    };
  }, [user?.id]);

  if (!user) return null;

  // Tampilkan menu riil sesuai role user yang sedang aktif
  const hasRole = (roles: UserRole[]) => roles.includes(user.role);

  const handleAuditSwitchRole = async (targetRole: UserRole) => {
    if (targetRole === user.role || switchingRole) return;
    setSwitchingRole(targetRole);
    try {
      const res = await authApi.auditSwitchRole(targetRole);
      setAuth(res.access_token, res.user);
      setBannerDismissed(false);
      window.dispatchEvent(new Event("synchtech:reminders-refresh"));
      navigate(getRoleHomePath(res.user.role), { replace: true });
    } catch {
      // biarkan role aktif tetap sama bila gagal
    } finally {
      setSwitchingRole(null);
    }
  };

  const visibleGroups = MENU_GROUPS.filter((g) => hasRole(g.roles)).map((g) => ({
    ...g,
    children: g.children?.filter((c) => hasRole(c.roles)),
  }));

  const toggleGroup = (id: string) => {
    setOpenGroups((prev) => ({ ...prev, [id]: !prev[id] }));
  };

  const handleLogout = () => {
    logout();
    navigate("/login", { replace: true });
  };

  const renderNav = (onNavigate?: () => void) => (
    <>
      <div className="px-5 py-4 border-b border-white/10 flex items-center gap-2.5">
        {companyLogo && (
          <img src={companyLogo} alt="Logo" className="h-8 w-8 rounded bg-white p-0.5 object-contain shrink-0" />
        )}
        <div className="min-w-0">
          <p className="text-sm font-bold tracking-tight text-white truncate">{companyName || "SynchTech"}</p>
          <p className="text-[10px] text-blue-200 truncate">Akuntansi &amp; Servis Laptop</p>
        </div>
      </div>
      <nav className="flex-1 overflow-y-auto px-2.5 py-3 space-y-1">
        {visibleGroups.map((group) => {
          const Icon = group.icon;
          if (group.to) {
            const active = location.pathname.startsWith(group.to);
            return (
              <Link
                key={group.id}
                to={group.to}
                onClick={onNavigate}
                className={`flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium transition ${
                  active ? "bg-brand-600 text-white" : "text-blue-100 hover:bg-white/10"
                }`}
              >
                <Icon className="h-4 w-4 shrink-0" />
                <span>{group.label}</span>
              </Link>
            );
          }

          if (!group.children || group.children.length === 0) return null;
          const isOpen = !!openGroups[group.id];
          const hasActiveChild = group.children.some((c) => location.pathname.startsWith(c.to));

          return (
            <div key={group.id}>
              <button
                type="button"
                onClick={() => toggleGroup(group.id)}
                className={`w-full flex items-center justify-between gap-2 rounded-lg px-3 py-2 text-sm font-medium transition ${
                  hasActiveChild ? "text-white bg-white/10" : "text-blue-100 hover:bg-white/10"
                }`}
              >
                <span className="flex items-center gap-2.5 min-w-0">
                  <Icon className="h-4 w-4 shrink-0" />
                  <span className="truncate">{group.label}</span>
                </span>
                <span className="flex items-center gap-1.5 shrink-0">
                  {group.id === "servis" && (reminders?.total ?? 0) > 0 && (
                    <span className="rounded-full bg-rose-500 text-white px-1.5 py-0.5 text-[10px] font-bold leading-none">
                      {reminders!.total}
                    </span>
                  )}
                  <ChevronDown
                    className={`h-3.5 w-3.5 transition-transform ${isOpen ? "rotate-180" : ""}`}
                  />
                </span>
              </button>
              {isOpen && (
                <div className="mt-0.5 ml-4 pl-3 border-l border-white/15 space-y-0.5">
                  {group.children.map((child) => {
                    const active = location.pathname.startsWith(child.to);
                    const isReminderLink = child.to === "/servis/pengingat";
                    return (
                      <Link
                        key={child.to}
                        to={child.to}
                        onClick={onNavigate}
                        className={`flex items-center justify-between gap-2 rounded-md px-2.5 py-1.5 text-xs font-medium transition ${
                          active
                            ? "bg-brand-600 text-white"
                            : "text-blue-200 hover:bg-white/10 hover:text-white"
                        }`}
                      >
                        <span>{child.label}</span>
                        {isReminderLink && (reminders?.total ?? 0) > 0 && (
                          <span className="rounded-full bg-rose-500 text-white px-1.5 py-0.5 text-[9px] font-bold leading-none">
                            {reminders!.total}
                          </span>
                        )}
                      </Link>
                    );
                  })}
                </div>
              )}
            </div>
          );
        })}
      </nav>
      <div className="p-3.5 border-t border-white/10 space-y-2.5">
        <div className="flex items-center gap-2 text-[11px]">
          <Activity className={`h-3.5 w-3.5 ${health?.db_ok ? "text-emerald-400" : "text-rose-400"}`} />
          <span className="text-blue-100">
            {health?.db_ok ? `Online • Node ${health.node_origin}` : "Offline / Failover"}
          </span>
        </div>
        <div className="rounded-lg bg-white/10 px-2.5 py-2">
          <p className="text-xs font-semibold text-white truncate">{user.full_name}</p>
          <p className="text-[11px] text-blue-200">{ROLE_LABELS[user.role]}</p>
        </div>
        <button
          type="button"
          onClick={handleLogout}
          className="w-full flex items-center justify-center gap-2 rounded-lg bg-white/10 hover:bg-rose-600 px-3 py-1.5 text-xs font-medium text-white transition"
        >
          <LogOut className="h-3.5 w-3.5" />
          Keluar
        </button>
      </div>
    </>
  );

  return (
    <div className="min-h-screen bg-slate-50 flex">
      <aside className={`no-print hidden md:flex md:flex-col bg-brand-900 shrink-0 sticky top-0 h-screen ${sidebarCompact ? "md:w-52" : "md:w-64"}`}>
        {renderNav()}
      </aside>

      {drawerOpen && (
        <div className="no-print fixed inset-0 z-50 md:hidden flex">
          <div className="fixed inset-0 bg-slate-900/60" onClick={() => setDrawerOpen(false)} />
          <aside className="relative w-64 max-w-[80vw] bg-brand-900 flex flex-col h-full z-10 shadow-xl">
            <button
              type="button"
              onClick={() => setDrawerOpen(false)}
              className="absolute top-4 right-3 text-blue-100 hover:text-white p-1"
              aria-label="Tutup menu"
            >
              <X className="h-5 w-5" />
            </button>
            {renderNav(() => setDrawerOpen(false))}
          </aside>
        </div>
      )}

      <div className="flex-1 flex flex-col min-w-0">
        <header className="no-print bg-white border-b border-slate-200 px-4 md:px-6 py-3.5 flex items-center justify-between gap-4 sticky top-0 z-30">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              onClick={() => setDrawerOpen(true)}
              className="md:hidden rounded-lg border border-slate-200 p-2 text-slate-700 hover:bg-slate-100"
              aria-label="Buka menu"
            >
              <Menu className="h-5 w-5" />
            </button>
            <div className="min-w-0">
              <h1 className="text-lg md:text-xl font-bold text-slate-900 truncate">{title}</h1>
              {subtitle && <p className="text-xs text-slate-500 truncate">{subtitle}</p>}
            </div>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            <Link
              to={user.role === "TEKNISI" ? "/pengaturan/tampilan" : "/pengaturan/perusahaan"}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 px-2.5 py-1.5 text-xs font-medium text-slate-700 transition"
              title="Buka Setting (Perusahaan, Tampilan, Desain Faktur)"
            >
              <Settings className="h-3.5 w-3.5 text-brand-600" />
              <span className="hidden sm:inline">Setting</span>
            </Link>
            <span
              className={`hidden sm:inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-[11px] font-medium ${
                health?.db_ok
                  ? "bg-emerald-50 text-emerald-700 border border-emerald-200"
                  : "bg-rose-50 text-rose-700 border border-rose-200"
              }`}
            >
              <span className={`h-1.5 w-1.5 rounded-full ${health?.db_ok ? "bg-emerald-500" : "bg-rose-500"}`} />
              {health?.db_ok ? `Server ${health.node_origin}` : "Failover"}
            </span>
          </div>
        </header>

        {auditMode && (
          <div className="no-print bg-amber-400 text-amber-950 text-xs font-bold px-4 py-1.5 flex flex-wrap items-center justify-between gap-2">
            <span>MODE AUDIT PRELAUNCH — Lihat halaman riil per role:</span>
            <div className="flex flex-wrap items-center gap-1">
              {AUDIT_ROLE_BUTTONS.map((btn) => {
                const active = user.role === btn.role;
                const busy = switchingRole === btn.role;
                return (
                  <button
                    key={btn.role}
                    type="button"
                    disabled={switchingRole !== null}
                    onClick={() => void handleAuditSwitchRole(btn.role)}
                    className={`rounded-md px-2.5 py-1 text-[11px] font-bold transition border ${
                      active
                        ? "bg-amber-950 text-amber-50 border-amber-950 shadow-sm"
                        : "bg-amber-200/90 hover:bg-white text-amber-950 border-amber-600/30"
                    }`}
                  >
                    {busy ? "..." : btn.label}
                  </button>
                );
              })}
            </div>
          </div>
        )}
        {!bannerDismissed &&
          (reminders?.total ?? 0) > 0 &&
          !location.pathname.startsWith("/servis/pengingat") && (
            <div className="no-print bg-rose-50 border-b border-rose-200 px-4 md:px-6 py-2 flex flex-wrap items-center justify-between gap-2 text-xs text-rose-900">
              <Link
                to="/servis/pengingat"
                className="inline-flex items-center gap-2 font-medium hover:underline"
              >
                <Bell className="h-3.5 w-3.5 text-rose-600 shrink-0" />
                <span>
                  <strong>{reminders!.total} pengingat servis:</strong>{" "}
                  {reminders!.belum_digarap_count} belum digarap,{" "}
                  {reminders!.terlambat_count} terlambat,{" "}
                  {reminders!.belum_diambil_count} belum diambil &gt; 7 hari →
                </span>
              </Link>
              <button
                type="button"
                onClick={() => setBannerDismissed(true)}
                className="text-rose-500 hover:text-rose-800 p-0.5"
                aria-label="Sembunyikan banner pengingat"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            </div>
          )}
        <main className="flex-1 p-4 md:p-6 max-w-7xl w-full mx-auto">{children}</main>
      </div>
    </div>
  );
}
