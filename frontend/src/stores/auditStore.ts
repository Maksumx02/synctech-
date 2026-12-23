import { create } from "zustand";

/** Status Mode Audit Pra-Peluncuran (dibaca dari /api/health, tidak disimpan di browser). */
interface AuditState {
  auditMode: boolean;
  setAuditMode: (v: boolean) => void;
}

export const useAuditStore = create<AuditState>()((set) => ({
  auditMode: false,
  setAuditMode: (v) => set({ auditMode: v }),
}));
