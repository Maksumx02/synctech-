import { Bot, Building2, FileText, FlaskConical, Palette, Users } from "lucide-react";
import { Link, useLocation } from "react-router-dom";
import { useAuthStore } from "../stores/authStore";
import type { UserRole } from "../types/api";

interface TabDef {
  to: string;
  label: string;
  icon: typeof Building2;
  roles: UserRole[];
}

const KASIR_UP: UserRole[] = ["ADMIN_KASIR", "SPV", "MANAGER", "OWNER"];
const SPV_UP: UserRole[] = ["SPV", "MANAGER", "OWNER"];
const ALL_ROLES: UserRole[] = ["TEKNISI", ...KASIR_UP];

const TABS: TabDef[] = [
  { to: "/pengaturan/perusahaan", label: "Perusahaan", icon: Building2, roles: KASIR_UP },
  { to: "/pengaturan/tampilan", label: "Tampilan", icon: Palette, roles: ALL_ROLES },
  { to: "/pengaturan/desain-faktur", label: "Desain Faktur", icon: FileText, roles: KASIR_UP },
  { to: "/pengaturan/pengguna", label: "Pengguna", icon: Users, roles: ["OWNER"] },
  { to: "/pengaturan/ai", label: "Asisten AI", icon: Bot, roles: ["OWNER"] },
  { to: "/pengaturan/uji-sistem", label: "Uji Sistem", icon: FlaskConical, roles: SPV_UP },
];

export function SettingTabs() {
  const role = useAuthStore((s) => s.user?.role);
  const { pathname } = useLocation();
  if (!role) return null;

  const visible = TABS.filter((t) => t.roles.includes(role));

  return (
    <div className="no-print mb-5 flex flex-wrap gap-1.5 border-b border-slate-200 pb-3">
      {visible.map((tab) => {
        const Icon = tab.icon;
        const active = pathname.startsWith(tab.to);
        return (
          <Link
            key={tab.to}
            to={tab.to}
            className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition border ${
              active
                ? "bg-brand-600 text-white border-brand-600 shadow-sm"
                : "bg-white text-slate-700 border-slate-200 hover:bg-slate-50"
            }`}
          >
            <Icon className="h-3.5 w-3.5" />
            {tab.label}
          </Link>
        );
      })}
    </div>
  );
}
