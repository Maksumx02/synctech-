export type DurationUnit = "Hari" | "Minggu" | "Bulan";

/** Konversi otomatis satuan hari -> minggu (kelipatan 7) atau bulan (kelipatan 30). */
export function normalizeDuration(
  amount: number,
  unit: DurationUnit
): { amount: number; unit: DurationUnit } {
  const n = Math.max(0, Math.floor(Number.isFinite(amount) ? amount : 0));
  if (n <= 0) return { amount: 0, unit };
  if (unit === "Hari") {
    if (n % 30 === 0) return { amount: n / 30, unit: "Bulan" };
    if (n % 7 === 0) return { amount: n / 7, unit: "Minggu" };
  }
  return { amount: n, unit };
}

export function formatDurationLabel(amount: number, unit: DurationUnit): string {
  const norm = normalizeDuration(amount, unit);
  if (norm.amount <= 0) return "";
  return `${norm.amount} ${norm.unit}`;
}

export function formatWarrantyDays(days: number): string {
  if (!Number.isFinite(days) || days <= 0) return "Tanpa Garansi";
  if (days % 365 === 0) return `${days / 365} Tahun`;
  if (days % 30 === 0) return `${days / 30} Bulan`;
  if (days % 7 === 0) return `${days / 7} Minggu`;
  return `${days} Hari`;
}
