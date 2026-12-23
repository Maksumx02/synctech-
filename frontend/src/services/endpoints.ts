import { apiClient } from "./apiClient";
import type {
  AccountType,
  AIStatusResponse,
  AuditLog,
  BalanceSheetReport,
  Brand,
  CashBankBalanceRow,
  CashFlowReport,
  Category,
  ChartOfAccount,
  CloudAIResponse,
  Contact,
  Customer,
  CustomerDevice,
  CustomerDeviceHistory,
  DeviceType,
  DownPaymentNote,
  GrossMarginReport,
  HealthResponse,
  IncomeStatementReport,
  ItemEntityType,
  ItemFull,
  ItemTechnician,
  JournalEntry,
  NormalBalance,
  OperationalSubType,
  OwnerFinanceQueryResponse,
  PartRequest,
  PartRequestStatus,
  PartUsageTechnician,
  PaymentMethod,
  PayrollCategory,
  PayrollPayment,
  PublicTrackingResponse,
  PurchaseInvoice,
  PurchaseInvoiceType,
  PurchaseOrder,
  QRLookupResponse,
  RecurringExpense,
  ReminderSummary,
  SalesInvoice,
  SalesItemType,
  SelfTestRunResponse,
  StockOpname,
  Supplier,
  TicketApprovePartResponse,
  TicketCancelResponse,
  TicketFull,
  TicketStatusHistoryItem,
  TicketTechnician,
  TokenResponse,
  User,
  UserRole,
  WhatsAppLinkResponse,
} from "../types/api";

export const healthApi = {
  check: () => apiClient.get<HealthResponse>("/health").then((r) => r.data),
};

export const authApi = {
  login: (username: string, password: string) =>
    apiClient.post<TokenResponse>("/auth/login", { username, password }).then((r) => r.data),
  qrLookup: (qr_card_token: string) =>
    apiClient.post<QRLookupResponse>("/auth/qr-lookup", { qr_card_token }).then((r) => r.data),
  qrPinLogin: (qr_card_token: string, pin: string) =>
    apiClient.post<TokenResponse>("/auth/qr-pin-login", { qr_card_token, pin }).then((r) => r.data),
  auditSwitchRole: (role: UserRole) =>
    apiClient.post<TokenResponse>("/auth/audit-switch-role", { role }).then((r) => r.data),
  me: () => apiClient.get<User>("/auth/me").then((r) => r.data),
};

export const usersApi = {
  list: () => apiClient.get<User[]>("/users").then((r) => r.data),
  create: (payload: {
    username: string;
    full_name: string;
    role: UserRole;
    password: string;
    pin: string;
    telegram_chat_id?: string | null;
    qr_card_token?: string | null;
  }) => apiClient.post<User>("/users", payload).then((r) => r.data),
  update: (
    userId: string,
    payload: {
      full_name?: string;
      role?: UserRole;
      password?: string;
      pin?: string;
      is_active?: boolean;
      regenerate_qr_card_token?: boolean;
    }
  ) => apiClient.patch<User>(`/users/${userId}`, payload).then((r) => r.data),
};

export const masterApi = {
  listBrands: () => apiClient.get<Brand[]>("/master/brands").then((r) => r.data),
  createBrand: (name: string) => apiClient.post<Brand>("/master/brands", { name }).then((r) => r.data),
  listDeviceTypes: () => apiClient.get<DeviceType[]>("/master/device-types").then((r) => r.data),
  createDeviceType: (name: string) => apiClient.post<DeviceType>("/master/device-types", { name }).then((r) => r.data),
  listCategories: () => apiClient.get<Category[]>("/master/categories").then((r) => r.data),
  createCategory: (payload: {
    name: string;
    entity_type: ItemEntityType;
    operational_subtype?: OperationalSubType | null;
    is_sparepart: boolean;
    parameter_definitions?: Array<{
      param_order: number;
      param_name: string;
      allowed_values: string[];
      is_required: boolean;
      format_template: string;
    }>;
  }) => apiClient.post<Category>("/master/categories", payload).then((r) => r.data),
  listItems: () => apiClient.get<Array<ItemFull | ItemTechnician>>("/master/items").then((r) => r.data),
  createItem: (payload: {
    sku?: string | null;
    category_id: string;
    brand_id?: string | null;
    series_spec: string;
    locked_params?: Record<string, string>;
    unit?: string;
    default_sell_price?: string;
    default_warranty_days?: number;
    min_stock_alert?: number;
  }) => apiClient.post<ItemFull>("/master/items", payload).then((r) => r.data),
  listCustomers: () => apiClient.get<Customer[]>("/master/customers").then((r) => r.data),
  createCustomer: (payload: {
    full_name: string;
    phone: string;
    address?: string;
    is_corporate?: boolean;
    credit_limit?: string;
  }) => apiClient.post<Customer>("/master/customers", payload).then((r) => r.data),
  listSuppliers: () => apiClient.get<Supplier[]>("/master/suppliers").then((r) => r.data),
  createSupplier: (payload: { name: string; phone?: string; bank_account?: string }) =>
    apiClient.post<Supplier>("/master/suppliers", payload).then((r) => r.data),
  listContacts: (role?: "customer" | "supplier") =>
    apiClient
      .get<Contact[]>("/master/contacts", { params: role ? { role } : undefined })
      .then((r) => r.data),
  createContact: (payload: {
    customer_code?: string | null;
    supplier_code?: string | null;
    full_name: string;
    phone: string;
    address?: string;
    bank_account?: string;
    qris_payload?: string | null;
    is_customer: boolean;
    is_supplier: boolean;
    is_corporate?: boolean;
    credit_limit?: string;
    notes?: string;
  }) => apiClient.post<Contact>("/master/contacts", payload).then((r) => r.data),
  updateContact: (
    contactKey: string,
    payload: {
      customer_code?: string | null;
      supplier_code?: string | null;
      full_name?: string;
      phone?: string;
      address?: string;
      bank_account?: string;
      qris_payload?: string | null;
      is_customer?: boolean;
      is_supplier?: boolean;
      is_corporate?: boolean;
      credit_limit?: string;
      notes?: string;
      is_active?: boolean;
    }
  ) => apiClient.patch<Contact>(`/master/contacts/${encodeURIComponent(contactKey)}`, payload).then((r) => r.data),
  listDevices: (params?: { customer_id?: string; q?: string }) =>
    apiClient.get<CustomerDevice[]>("/master/devices", { params }).then((r) => r.data),
  createDevice: (payload: {
    device_code?: string | null;
    customer_id: string;
    brand_id: string;
    device_model: string;
    serial_number?: string;
    asset_label?: string;
    notes?: string;
  }) => apiClient.post<CustomerDevice>("/master/devices", payload).then((r) => r.data),
  getDeviceHistory: (deviceId: string) =>
    apiClient.get<CustomerDeviceHistory>(`/master/devices/${deviceId}/history`).then((r) => r.data),
};

export const ticketsApi = {
  create: (payload: {
    ticket_number?: string | null;
    customer_id: string;
    device_id?: string | null;
    device_code?: string | null;
    device_type_id?: string | null;
    asset_label?: string | null;
    unit_left_at_shop?: boolean;
    indent_part_name?: string | null;
    brand_id: string;
    device_model: string;
    serial_number?: string;
    accessories_included?: string;
    initial_complaint: string;
    physical_condition_notes?: string;
    estimated_duration?: string;
    estimated_service_fee?: string;
    estimated_part_cost?: string;
  }) => apiClient.post<TicketFull>("/tickets", payload).then((r) => r.data),
  list: () => apiClient.get<Array<TicketFull | TicketTechnician>>("/tickets").then((r) => r.data),
  listPool: () => apiClient.get<Array<TicketFull | TicketTechnician>>("/tickets/pool").then((r) => r.data),
  listAllPartRequests: (status?: PartRequestStatus) =>
    apiClient
      .get<PartRequest[]>("/tickets/part-requests", { params: status ? { status } : undefined })
      .then((r) => r.data),
  claim: (ticketId: string) =>
    apiClient.post<TicketFull | TicketTechnician>(`/tickets/${ticketId}/claim`).then((r) => r.data),
  diagnose: (
    ticketId: string,
    payload: {
      diagnosis_damage: string;
      diagnosis_action: string;
      diagnosis_ic_location: string;
      diagnosis_notes?: string;
      estimated_service_fee?: string;
      estimated_part_cost?: string;
    }
  ) =>
    apiClient
      .post<TicketFull | TicketTechnician>(`/tickets/${ticketId}/diagnosis`, payload)
      .then((r) => r.data),
  requestPart: (
    ticketId: string,
    payload: {
      item_id?: string | null;
      category_id: string;
      brand_id?: string | null;
      series_spec: string;
      locked_params: Record<string, string>;
      quantity: number;
      estimated_sell_price?: string;
    }
  ) => apiClient.post<PartRequest>(`/tickets/${ticketId}/part-requests`, payload).then((r) => r.data),
  confirmPartCustomer: (requestId: string) =>
    apiClient.post<PartRequest>(`/tickets/part-requests/${requestId}/confirm-customer`).then((r) => r.data),
  approvePartRequest: (
    requestId: string,
    payload: { supplier_id?: string | null; estimated_unit_cost?: string; notes?: string }
  ) =>
    apiClient
      .post<TicketApprovePartResponse>(`/tickets/part-requests/${requestId}/approve`, payload)
      .then((r) => r.data),
  rejectPartRequest: (requestId: string, reason: string) =>
    apiClient.post<PartRequest>(`/tickets/part-requests/${requestId}/reject`, { reason }).then((r) => r.data),
  reservePart: (
    ticketId: string,
    payload: { qr_code?: string; item_id?: string; quantity?: number; unit_sell_price?: string; warranty_days?: number }
  ) =>
    apiClient
      .post<PartUsageTechnician>(`/tickets/${ticketId}/reserve-part`, payload)
      .then((r) => r.data),
  listPartUsages: (ticketId: string) =>
    apiClient.get<PartUsageTechnician[]>(`/tickets/${ticketId}/part-usages`).then((r) => r.data),
  unreservePart: (usageId: string, reason: string) =>
    apiClient
      .post<PartUsageTechnician>(`/tickets/part-usages/${usageId}/unreserve`, { reason })
      .then((r) => r.data),
  startRunningTest: (ticketId: string) =>
    apiClient.post<TicketFull | TicketTechnician>(`/tickets/${ticketId}/running-test`).then((r) => r.data),
  finish: (ticketId: string, payload: { is_interrupted: boolean; interruption_reason?: string }) =>
    apiClient.post<TicketFull | TicketTechnician>(`/tickets/${ticketId}/finish`, payload).then((r) => r.data),
  cancel: (ticketId: string, reason: string) =>
    apiClient.post<TicketCancelResponse>(`/tickets/${ticketId}/cancel`, { reason }).then((r) => r.data),
  markUnitArrived: (ticketId: string) =>
    apiClient.post<TicketFull>(`/tickets/${ticketId}/unit-arrived`).then((r) => r.data),
  createRma: (payload: {
    parent_sales_invoice_id: string;
    complaint: string;
    physical_condition_notes?: string;
  }) => apiClient.post<TicketFull>("/tickets/rma", payload).then((r) => r.data),
  getWhatsappLink: (ticketId: string) =>
    apiClient.get<WhatsAppLinkResponse>(`/tickets/${ticketId}/whatsapp-link`).then((r) => r.data),
  getHistory: (ticketId: string) =>
    apiClient.get<TicketStatusHistoryItem[]>(`/tickets/${ticketId}/history`).then((r) => r.data),
  getReminders: () =>
    apiClient.get<ReminderSummary>("/tickets/reminders").then((r) => r.data),
};

export const publicApi = {
  track: (token: string) =>
    apiClient.get<PublicTrackingResponse>(`/public/track/${encodeURIComponent(token)}`).then((r) => r.data),
};

export const qrApi = {
  fetchPngBlobUrl: async (path: string): Promise<string> => {
    const res = await apiClient.get(path, { responseType: "blob" });
    return URL.createObjectURL(res.data);
  },
  ticketPublicPath: (ticketId: string) => `/qr/ticket/${ticketId}/public`,
  ticketUnitPath: (ticketId: string) => `/qr/ticket/${ticketId}/unit`,
  ticketReceiptPath: (ticketId: string) => `/qr/ticket/${ticketId}/receipt`,
  partPath: (qrCode: string) => `/qr/part/${encodeURIComponent(qrCode)}`,
  invoiceWarrantyPath: (invoiceId: string) => `/qr/invoice/${invoiceId}/warranty`,
  userCardPath: (userId: string) => `/qr/user/${userId}/card`,
  renderPath: (data: string) => `/qr/render?data=${encodeURIComponent(data)}`,
  nextCode: (
    kind:
      | "customer"
      | "supplier"
      | "item"
      | "service"
      | "ticket"
      | "sales_invoice"
      | "purchase_invoice"
      | "dp"
      | "user_card"
      | "device"
  ) =>
    apiClient
      .get<{ kind: string; code: string }>("/qr/next-code", { params: { kind } })
      .then((r) => r.data),
};

export const transactionsApi = {
  listPurchaseOrders: () => apiClient.get<PurchaseOrder[]>("/transactions/purchase-orders").then((r) => r.data),
  listPurchaseInvoices: () => apiClient.get<PurchaseInvoice[]>("/transactions/purchase-invoices").then((r) => r.data),
  createPurchaseInvoice: (payload: {
    invoice_number?: string | null;
    invoice_type: PurchaseInvoiceType;
    supplier_id?: string | null;
    supplier_invoice_ref?: string;
    purchase_order_id?: string | null;
    payment_method: PaymentMethod;
    account_id?: string | null;
    shipping_cost?: string;
    notes?: string;
    items: Array<{ item_id: string; quantity: number; unit_price: string; description?: string }>;
  }) => apiClient.post<PurchaseInvoice>("/transactions/purchase-invoices", payload).then((r) => r.data),
  voidPurchaseInvoice: (invoiceId: string, reason: string) =>
    apiClient.post<PurchaseInvoice>(`/transactions/purchase-invoices/${invoiceId}/void`, { reason }).then((r) => r.data),
  listDownPayments: () => apiClient.get<DownPaymentNote[]>("/transactions/down-payments").then((r) => r.data),
  createDownPayment: (payload: {
    dp_number?: string | null;
    ticket_id: string;
    amount: string;
    payment_method: PaymentMethod;
    account_id?: string | null;
  }) => apiClient.post<DownPaymentNote>("/transactions/down-payments", payload).then((r) => r.data),
  settleCancelledDp: (
    dpId: string,
    payload: {
      refund_amount: string;
      check_fee_amount: string;
      refund_method: PaymentMethod;
      account_id?: string | null;
      settlement_notes?: string;
    }
  ) =>
    apiClient
      .post<DownPaymentNote>(`/transactions/down-payments/${dpId}/settle-cancel`, payload)
      .then((r) => r.data),
  listSalesInvoices: () => apiClient.get<SalesInvoice[]>("/transactions/sales-invoices").then((r) => r.data),
  checkoutSalesInvoice: (payload: {
    invoice_number?: string | null;
    ticket_id?: string | null;
    receipt_qr_code?: string | null;
    customer_id?: string | null;
    service_fee?: string;
    service_description?: string;
    service_warranty_days?: number;
    extra_items?: Array<{
      item_type: SalesItemType;
      item_id?: string | null;
      description: string;
      quantity: number;
      unit_price: string;
      warranty_days: number;
    }>;
    discount_amount?: string;
    payment_splits: Array<{
      payment_method: PaymentMethod;
      account_id?: string | null;
      amount: string;
      reference_number?: string;
    }>;
  }) => apiClient.post<SalesInvoice>("/transactions/sales-invoices/checkout", payload).then((r) => r.data),
  voidSalesInvoice: (invoiceId: string, reason: string) =>
    apiClient.post<SalesInvoice>(`/transactions/sales-invoices/${invoiceId}/void`, { reason }).then((r) => r.data),
  listStockOpnames: () => apiClient.get<StockOpname[]>("/transactions/stock-opnames").then((r) => r.data),
  createStockOpname: (payload: {
    notes?: string;
    lines: Array<{ item_id: string; physical_qty: number; notes?: string }>;
  }) => apiClient.post<StockOpname>("/transactions/stock-opnames", payload).then((r) => r.data),
  approveStockOpname: (opnameId: string) =>
    apiClient.post<StockOpname>(`/transactions/stock-opnames/${opnameId}/approve`).then((r) => r.data),
  listRecurringExpenses: () =>
    apiClient.get<RecurringExpense[]>("/transactions/recurring-expenses").then((r) => r.data),
  listDueRecurringReminders: () =>
    apiClient.get<RecurringExpense[]>("/transactions/recurring-expenses/due-reminders").then((r) => r.data),
  createRecurringExpense: (payload: {
    name: string;
    due_day_of_month: number;
    reminder_days_before: number;
    estimated_amount: string;
    item_id: string;
    expense_account_id: string;
  }) => apiClient.post<RecurringExpense>("/transactions/recurring-expenses", payload).then((r) => r.data),
};

export const accountingApi = {
  listCoa: () => apiClient.get<ChartOfAccount[]>("/accounting/coa").then((r) => r.data),
  createCoa: (payload: {
    code: string;
    name: string;
    account_type: AccountType;
    normal_balance: NormalBalance;
    is_cash_or_bank?: boolean;
    opening_balance?: string;
  }) => apiClient.post<ChartOfAccount>("/accounting/coa", payload).then((r) => r.data),
  updateOpeningBalance: (accountId: string, opening_balance: string, reason: string) =>
    apiClient
      .patch<ChartOfAccount>(`/accounting/coa/${accountId}/opening-balance`, { opening_balance, reason })
      .then((r) => r.data),
  listCashBankAccounts: () =>
    apiClient.get<ChartOfAccount[]>("/accounting/cash-bank/accounts").then((r) => r.data),
  getCashBankBalances: () =>
    apiClient.get<CashBankBalanceRow[]>("/accounting/cash-bank/balances").then((r) => r.data),
  transferCashBank: (payload: {
    from_account_id: string;
    to_account_id: string;
    amount: string;
    notes?: string;
  }) => apiClient.post<JournalEntry>("/accounting/cash-bank/transfer", payload).then((r) => r.data),
  listPayroll: () => apiClient.get<PayrollPayment[]>("/accounting/payroll").then((r) => r.data),
  createPayroll: (payload: {
    category: PayrollCategory;
    recipient_name: string;
    amount: string;
    account_id?: string | null;
    period_label?: string;
    notes?: string;
  }) => apiClient.post<PayrollPayment>("/accounting/payroll", payload).then((r) => r.data),
  listJournals: () => apiClient.get<JournalEntry[]>("/accounting/journals").then((r) => r.data),
  getGrossMargin: (params?: { start_date?: string; end_date?: string }) =>
    apiClient.get<GrossMarginReport>("/accounting/reports/gross-margin", { params }).then((r) => r.data),
  getIncomeStatement: (params?: { start_date?: string; end_date?: string }) =>
    apiClient.get<IncomeStatementReport>("/accounting/reports/income-statement", { params }).then((r) => r.data),
  getCashFlow: (params?: { start_date?: string; end_date?: string }) =>
    apiClient.get<CashFlowReport>("/accounting/reports/cash-flow", { params }).then((r) => r.data),
  getBalanceSheet: (params?: { as_of_date?: string }) =>
    apiClient.get<BalanceSheetReport>("/accounting/reports/balance-sheet", { params }).then((r) => r.data),
  listAuditLogs: () => apiClient.get<AuditLog[]>("/accounting/audit-logs").then((r) => r.data),
};

export const aiApi = {
  status: () => apiClient.get<AIStatusResponse>("/ai/status").then((r) => r.data),
  ownerFinanceQuery: (question: string) =>
    apiClient.post<OwnerFinanceQueryResponse>("/ai/owner/finance-query", { question }).then((r) => r.data),
  diagnosisAssist: (payload: { brand: string; device_model: string; symptoms: string; ic_code?: string }) =>
    apiClient.post<CloudAIResponse>("/ai/diagnosis-assist", payload).then((r) => r.data),
  translateCustomer: (payload: { technical_notes: string; ticket_status_label?: string }) =>
    apiClient.post<CloudAIResponse>("/ai/translate-customer", payload).then((r) => r.data),
};

export const selftestApi = {
  run: () => apiClient.post<SelfTestRunResponse>("/selftest/run").then((r) => r.data),
};
