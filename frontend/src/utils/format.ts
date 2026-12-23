import type { CategoryParamDef, TicketStatus, UserRole } from "../types/api";

export function formatIDR(value: string | number | null | undefined): string {
  const num = typeof value === "string" ? Number(value) : value ?? 0;
  if (!Number.isFinite(num)) return "Rp 0";
  return new Intl.NumberFormat("id-ID", {
    style: "currency",
    currency: "IDR",
    maximumFractionDigits: 0,
  }).format(num);
}

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return "-";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return new Intl.DateTimeFormat("id-ID", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(d);
}

export function buildStandardizedPartName(params: {
  categoryName: string;
  brandName?: string;
  seriesSpec: string;
  lockedParams: Record<string, string>;
  paramDefs: CategoryParamDef[];
}): string {
  const parts: string[] = [];
  if (params.categoryName.trim()) parts.push(params.categoryName.trim());
  if (params.brandName && params.brandName.trim() && params.brandName.trim().toLowerCase() !== "universal") {
    parts.push(params.brandName.trim());
  }
  if (params.seriesSpec.trim()) parts.push(params.seriesSpec.trim());

  const sorted = [...params.paramDefs].sort((a, b) => a.param_order - b.param_order);
  for (const def of sorted) {
    const val = params.lockedParams[def.param_name];
    if (val && val.trim()) {
      const tpl = def.format_template || "{value}";
      parts.push(tpl.replace("{value}", val.trim()));
    }
  }
  return parts.join(" ");
}

export const ROLE_LABELS: Record<UserRole, string> = {
  TEKNISI: "Teknisi",
  ADMIN_KASIR: "Admin / Kasir",
  SPV: "Supervisor (SPV)",
  MANAGER: "Manager",
  OWNER: "Owner",
};

export const TICKET_STATUS_META: Record<
  TicketStatus,
  { label: string; badgeClass: string }
> = {
  MASUK: { label: "MASUK (Bursa)", badgeClass: "bg-slate-100 text-slate-700" },
  DIKERJAKAN: { label: "DIKERJAKAN", badgeClass: "bg-blue-100 text-blue-700" },
  DIAGNOSA: { label: "DIAGNOSA", badgeClass: "bg-indigo-100 text-indigo-700" },
  MENUNGGU_PART: { label: "MENUNGGU PART", badgeClass: "bg-amber-100 text-amber-800" },
  PERBAIKAN: { label: "PERBAIKAN", badgeClass: "bg-sky-100 text-sky-700" },
  RUNNING_TEST: { label: "RUNNING TEST", badgeClass: "bg-purple-100 text-purple-700" },
  SELESAI: { label: "SELESAI", badgeClass: "bg-emerald-100 text-emerald-700" },
  LUNAS: { label: "LUNAS", badgeClass: "bg-green-100 text-green-800" },
  BATAL: { label: "BATAL", badgeClass: "bg-rose-100 text-rose-700" },
};

export const ADMIN_ORDER_STATUS_META: Record<
  TicketStatus,
  { label: string; badgeClass: string }
> = {
  MASUK: { label: "Order Masuk", badgeClass: "bg-slate-100 text-slate-700" },
  DIKERJAKAN: { label: "Proses Teknisi", badgeClass: "bg-blue-100 text-blue-700" },
  DIAGNOSA: { label: "Diagnosa", badgeClass: "bg-indigo-100 text-indigo-700" },
  MENUNGGU_PART: { label: "Menunggu Part", badgeClass: "bg-amber-100 text-amber-800" },
  PERBAIKAN: { label: "Perbaikan", badgeClass: "bg-sky-100 text-sky-700" },
  RUNNING_TEST: { label: "Uji QC", badgeClass: "bg-purple-100 text-purple-700" },
  SELESAI: { label: "Siap Ditagih", badgeClass: "bg-emerald-100 text-emerald-700" },
  LUNAS: { label: "Lunas", badgeClass: "bg-green-100 text-green-800" },
  BATAL: { label: "Dibatalkan", badgeClass: "bg-rose-100 text-rose-700" },
};

export const PUBLIC_PROGRESS_STEPS: Array<{ label: string; codes: TicketStatus[] }> = [
  { label: "Diterima", codes: ["MASUK"] },
  { label: "Sedang Dicek", codes: ["DIKERJAKAN", "DIAGNOSA"] },
  { label: "Menunggu Part", codes: ["MENUNGGU_PART"] },
  { label: "Perbaikan", codes: ["PERBAIKAN"] },
  { label: "Quality Control Akhir", codes: ["RUNNING_TEST"] },
  { label: "Selesai Siap Diambil", codes: ["SELESAI"] },
  { label: "Sudah Diambil", codes: ["LUNAS"] },
];
