import { create } from "zustand";
import { persist } from "zustand/middleware";

export type PaperSize = "80mm" | "A5" | "A4";

export interface InvoiceTemplateConfig {
  companyName: string;
  companyTagline: string;
  companyAddress: string;
  companyPhone: string;
  companyEmail: string;
  companyWebsite: string;
  companyNpwp: string;
  companyBankInfo: string;
  companyLogoDataUrl: string;
  paperSize: PaperSize;
  footerNote: string;
  qrisLabel: string;
  qrisPayload: string;
  showTrackingCode: boolean;
  showPaymentQris: boolean;
  showInitialCheck: boolean;
  showSignatureBox: boolean;
  showInterruptionNote: boolean;
}

interface InvoiceTemplateState extends InvoiceTemplateConfig {
  updateTemplate: (patch: Partial<InvoiceTemplateConfig>) => void;
  resetTemplate: () => void;
}

export const DEFAULT_INVOICE_TEMPLATE: InvoiceTemplateConfig = {
  companyName: "Synctech Solution",
  companyTagline: "Servis Laptop, CPU, Printer & Proyektor",
  companyAddress: "Jl Arif Rahman Hakim No122B, Gresik",
  companyPhone: "CP 1: 089528053990 | CP 2: 089699810815",
  companyEmail: "",
  companyWebsite: "",
  companyNpwp: "",
  companyBankInfo: "",
  companyLogoDataUrl: "",
  paperSize: "A5",
  footerNote: "Barang yang tidak diambil lebih dari 30 hari di luar tanggung jawab kami. Simpan faktur ini untuk klaim garansi.",
  qrisLabel: "QRIS DANA / Bank",
  qrisPayload: "SYNCHTECH-QRIS-STORE",
  showTrackingCode: true,
  showPaymentQris: true,
  showInitialCheck: true,
  showSignatureBox: true,
  showInterruptionNote: true,
};

export const useInvoiceTemplateStore = create<InvoiceTemplateState>()(
  persist(
    (set) => ({
      ...DEFAULT_INVOICE_TEMPLATE,
      updateTemplate: (patch) => set((state) => ({ ...state, ...patch })),
      resetTemplate: () => set({ ...DEFAULT_INVOICE_TEMPLATE }),
    }),
    {
      name: "synchtech-invoice-template",
      version: 2,
      migrate: (persistedState: unknown, version: number) => {
        const s = (persistedState as Partial<InvoiceTemplateConfig>) ?? {};
        if (version < 2) {
          const isOldPlaceholder =
            !s.companyAddress ||
            s.companyAddress.includes("Contoh Workshop") ||
            s.companyPhone === "0812-0000-0000";
          return {
            ...DEFAULT_INVOICE_TEMPLATE,
            ...s,
            companyName: isOldPlaceholder ? DEFAULT_INVOICE_TEMPLATE.companyName : (s.companyName ?? DEFAULT_INVOICE_TEMPLATE.companyName),
            companyTagline: isOldPlaceholder ? DEFAULT_INVOICE_TEMPLATE.companyTagline : (s.companyTagline ?? DEFAULT_INVOICE_TEMPLATE.companyTagline),
            companyAddress: isOldPlaceholder ? DEFAULT_INVOICE_TEMPLATE.companyAddress : (s.companyAddress ?? DEFAULT_INVOICE_TEMPLATE.companyAddress),
            companyPhone: isOldPlaceholder ? DEFAULT_INVOICE_TEMPLATE.companyPhone : (s.companyPhone ?? DEFAULT_INVOICE_TEMPLATE.companyPhone),
            paperSize: s.paperSize === "80mm" && isOldPlaceholder ? "A5" : (s.paperSize ?? "A5"),
          };
        }
        return { ...DEFAULT_INVOICE_TEMPLATE, ...s };
      },
    }
  )
);
