// SynchTech Solution Accounting — TypeScript API Contracts (v2.0)

export type UserRole = "TEKNISI" | "ADMIN_KASIR" | "SPV" | "MANAGER" | "OWNER";
export type ItemEntityType = "BARANG_DAGANG" | "BARANG_OPERASIONAL" | "BARANG_SERVIS";
export type OperationalSubType = "RUTIN_BULANAN" | "CONSUMABLE";
export type TicketType = "REGULER" | "GARANSI_RMA";

export type TicketStatus =
  | "MASUK"
  | "DIKERJAKAN"
  | "DIAGNOSA"
  | "MENUNGGU_PART"
  | "PERBAIKAN"
  | "RUNNING_TEST"
  | "SELESAI"
  | "LUNAS"
  | "BATAL";

export type PartRequestStatus =
  | "REQUESTED"
  | "CUSTOMER_CONFIRMED"
  | "APPROVED_SPV"
  | "REJECTED"
  | "PO_CREATED"
  | "RECEIVED"
  | "CANCELLED";

export type PartUsageStatus = "RESERVED" | "INSTALLED" | "UNRESERVED" | "INVOICED";
export type PurchaseOrderStatus =
  | "DRAFT"
  | "APPROVED"
  | "ORDERED"
  | "PARTIALLY_RECEIVED"
  | "RECEIVED"
  | "CANCELLED";
export type PurchaseInvoiceType = "SPAREPART_INVENTORY" | "OPERATIONAL_EXPENSE";
export type DocumentStatus = "POSTED" | "VOIDED";
export type PaymentMethod = "CASH" | "BANK_TRANSFER" | "QRIS" | "CREDIT_AP" | "RECEIVABLE_AR";
export type DPStatus =
  | "ACTIVE"
  | "APPLIED"
  | "REFUNDED_FULL"
  | "PARTIAL_CHECK_FEE"
  | "FORFEITED_CHECK_FEE"
  | "VOIDED";
export type SalesInvoiceStatus = "UNPAID" | "PARTIAL" | "PAID" | "VOIDED";
export type SalesItemType = "SERVICE_FEE" | "SPAREPART" | "CHECK_FEE";
export type StockOpnameStatus = "DRAFT" | "SUBMITTED" | "APPROVED" | "REJECTED";
export type AccountType = "ASSET" | "LIABILITY" | "EQUITY" | "REVENUE" | "EXPENSE" | "COGS";
export type NormalBalance = "DEBIT" | "CREDIT";

export interface HealthResponse {
  status: string;
  app: string;
  version: string;
  node_origin: "PC" | "GW";
  audit_prelaunch?: boolean;
  db_ok: boolean;
  timestamp: string;
}

export interface User {
  id: string;
  username: string;
  full_name: string;
  role: UserRole;
  telegram_chat_id: string | null;
  is_active: boolean;
  last_login_at: string | null;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  user: User;
}

export interface QRLookupResponse {
  user_id: string;
  username: string;
  full_name: string;
  role: UserRole;
  requires_pin: boolean;
}

export interface Brand {
  id: string;
  name: string;
  is_active: boolean;
  created_at: string;
}

export interface DeviceType {
  id: string;
  name: string;
  is_active: boolean;
  created_at: string;
}

export interface CategoryParamDef {
  id: string;
  param_order: number;
  param_name: string;
  allowed_values: string[];
  is_required: boolean;
  format_template: string;
}

export interface Category {
  id: string;
  name: string;
  entity_type: ItemEntityType;
  operational_subtype: OperationalSubType | null;
  is_sparepart: boolean;
  is_active: boolean;
  parameter_definitions: CategoryParamDef[];
}

export interface Customer {
  id: string;
  customer_code: string;
  full_name: string;
  phone: string;
  address: string | null;
  is_corporate: boolean;
  credit_limit: string;
  qris_payload: string | null;
  notes: string | null;
  is_active: boolean;
  created_at: string;
}

export interface Supplier {
  id: string;
  supplier_code: string;
  name: string;
  phone: string | null;
  address: string | null;
  bank_account: string | null;
  qris_payload: string | null;
  notes: string | null;
  is_active: boolean;
  created_at: string;
}

export interface Contact {
  contact_key: string;
  customer_id: string | null;
  supplier_id: string | null;
  customer_code: string | null;
  supplier_code: string | null;
  full_name: string;
  phone: string;
  address: string | null;
  bank_account: string | null;
  qris_payload: string | null;
  is_customer: boolean;
  is_supplier: boolean;
  is_corporate: boolean;
  credit_limit: string;
  notes: string | null;
  is_active: boolean;
}

export interface CustomerDevice {
  id: string;
  device_code: string;
  customer_id: string;
  customer_name: string;
  customer_code: string;
  brand_id: string;
  brand_name: string;
  device_type_id: string | null;
  device_type_name: string | null;
  device_model: string;
  serial_number: string | null;
  asset_label: string | null;
  notes: string | null;
  is_active: boolean;
  ticket_count: number;
  last_service_at: string | null;
  created_at: string;
}

export interface DeviceHistoryTicketItem {
  id: string;
  ticket_number: string;
  ticket_type: string;
  status: TicketStatus;
  initial_complaint: string;
  physical_condition_notes: string | null;
  diagnosis_damage: string | null;
  diagnosis_action: string | null;
  diagnosis_ic_location: string | null;
  is_under_warranty: boolean;
  created_at: string;
  completed_at: string | null;
}

export interface CustomerDeviceHistory {
  device: CustomerDevice;
  tickets: DeviceHistoryTicketItem[];
}

export interface ItemFull {
  id: string;
  sku: string;
  entity_type: ItemEntityType;
  operational_subtype: OperationalSubType | null;
  category_id: string;
  brand_id: string | null;
  series_spec: string;
  locked_params: Record<string, string>;
  standardized_name: string;
  unit: string;
  hpp_average: string;
  default_sell_price: string;
  default_warranty_days: number;
  stock_on_hand: number;
  stock_reserved: number;
  stock_available: number;
  min_stock_alert: number;
  default_expense_account_id: string | null;
  is_active: boolean;
}

export interface ItemTechnician {
  id: string;
  sku: string;
  entity_type: ItemEntityType;
  category_id: string;
  brand_id: string | null;
  series_spec: string;
  locked_params: Record<string, string>;
  standardized_name: string;
  unit: string;
  default_sell_price: string;
  default_warranty_days: number;
  stock_on_hand: number;
  stock_reserved: number;
  stock_available: number;
  is_active: boolean;
}

export interface TicketFull {
  id: string;
  ticket_number: string;
  public_qr_token: string;
  unit_qr_code: string;
  receipt_qr_code: string;
  ticket_type: TicketType;
  parent_sales_invoice_id: string | null;
  is_under_warranty: boolean;
  customer_id: string;
  received_by_id: string;
  technician_id: string | null;
  claimed_at: string | null;
  device_id: string | null;
  device_code: string | null;
  device_type_id: string | null;
  device_type_name: string | null;
  asset_label: string | null;
  unit_left_at_shop: boolean;
  brand_id: string;
  device_model: string;
  serial_number: string | null;
  accessories_included: string | null;
  initial_complaint: string;
  physical_condition_notes: string | null;
  status: TicketStatus;
  diagnosis_damage: string | null;
  diagnosis_action: string | null;
  diagnosis_ic_location: string | null;
  diagnosis_notes: string | null;
  diagnosed_at: string | null;
  estimated_duration: string | null;
  estimated_due_at?: string | null;
  estimated_service_fee: string;
  estimated_part_cost: string;
  customer_confirmed_at: string | null;
  running_test_started_at: string | null;
  running_test_completed_at: string | null;
  running_test_duration_minutes: number | null;
  is_interrupted_finish: boolean;
  interruption_reason: string | null;
  cancelled_at: string | null;
  cancellation_reason: string | null;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface TicketTechnician {
  id: string;
  ticket_number: string;
  unit_qr_code: string;
  ticket_type: TicketType;
  is_under_warranty: boolean;
  device_id: string | null;
  device_code: string | null;
  device_type_id: string | null;
  device_type_name: string | null;
  asset_label: string | null;
  unit_left_at_shop: boolean;
  brand_id: string;
  device_model: string;
  serial_number: string | null;
  accessories_included: string | null;
  initial_complaint: string;
  physical_condition_notes: string | null;
  status: TicketStatus;
  technician_id: string | null;
  claimed_at: string | null;
  diagnosis_damage: string | null;
  diagnosis_action: string | null;
  diagnosis_ic_location: string | null;
  diagnosis_notes: string | null;
  diagnosed_at: string | null;
  estimated_duration: string | null;
  estimated_due_at?: string | null;
  running_test_started_at: string | null;
  running_test_completed_at: string | null;
  running_test_duration_minutes: number | null;
  is_interrupted_finish: boolean;
  interruption_reason: string | null;
  created_at: string;
  updated_at: string;
}

export interface PartRequest {
  id: string;
  ticket_id: string;
  requested_by_id: string;
  item_id: string | null;
  category_id: string;
  brand_id: string | null;
  series_spec: string;
  locked_params: Record<string, string>;
  standardized_part_name: string;
  quantity: number;
  estimated_sell_price: string;
  status: PartRequestStatus;
  customer_confirmed_at: string | null;
  approved_by_id: string | null;
  approved_at: string | null;
  rejection_reason: string | null;
  purchase_order_id: string | null;
  created_at: string;
}

export interface TicketApprovePartResponse {
  part_request: PartRequest;
  purchase_order_id: string;
  purchase_order_number: string;
  generated_qr_codes: string[];
}

export interface PartUsageTechnician {
  id: string;
  ticket_id: string;
  item_id: string;
  sparepart_unit_qr_id: string | null;
  quantity: number;
  unit_sell_price: string;
  warranty_days: number;
  usage_status: PartUsageStatus;
  reserved_at: string;
  unreserved_at: string | null;
  unreserve_reason: string | null;
}

export interface TicketCancelResponse {
  ticket: TicketFull;
  unreserved_part_count: number;
  active_dp_ids: string[];
  active_dp_total: string;
}

export interface TicketStatusHistoryItem {
  id: string;
  ticket_id: string;
  from_status: TicketStatus | null;
  to_status: TicketStatus;
  to_status_label: string;
  changed_by_name: string;
  notes: string | null;
  changed_at: string;
}

export interface PublicTrackingHistoryItem {
  status_code: TicketStatus;
  status_label: string;
  notes: string | null;
  changed_at: string;
}

export type ReminderKind = "BELUM_DIGARAP" | "TERLAMBAT" | "BELUM_DIAMBIL";

export interface ReminderItem {
  ticket_id: string;
  ticket_number: string;
  device_code: string | null;
  customer_name: string;
  customer_phone: string | null;
  device_label: string;
  status: TicketStatus;
  kind: ReminderKind;
  kind_label: string;
  days_elapsed: number;
  estimated_due_at: string | null;
  message: string;
}

export interface ReminderSummary {
  total: number;
  belum_digarap_count: number;
  terlambat_count: number;
  belum_diambil_count: number;
  items: ReminderItem[];
}

export interface PublicTrackingPartItem {
  name: string;
  quantity: number;
  sell_price: string;
}

export interface PublicTrackingResponse {
  ticket_number: string;
  ticket_type: TicketType;
  device_brand: string;
  device_model: string;
  masked_phone: string;
  status_code: TicketStatus;
  status_label: string;
  initial_complaint: string;
  accessories_included: string | null;
  estimated_duration: string | null;
  estimated_due_at?: string | null;
  estimated_service_fee: string;
  estimated_part_cost: string;
  estimated_total: string | null;
  dp_paid_total: string;
  approved_parts: PublicTrackingPartItem[];
  status_history?: PublicTrackingHistoryItem[];
  is_under_warranty: boolean;
  created_at: string;
  updated_at: string;
}

export interface WhatsAppLinkResponse {
  ticket_number: string;
  customer_phone: string;
  whatsapp_url: string;
  message: string;
}

export interface PurchaseOrder {
  id: string;
  po_number: string;
  supplier_id: string | null;
  ticket_part_request_id: string | null;
  approved_by_id: string | null;
  status: PurchaseOrderStatus;
  notes: string | null;
  items: Array<{
    id: string;
    item_id: string | null;
    description: string;
    quantity: number;
    estimated_unit_cost: string;
  }>;
  created_at: string;
}

export interface PurchaseInvoice {
  id: string;
  invoice_number: string;
  supplier_invoice_ref: string | null;
  invoice_type: PurchaseInvoiceType;
  supplier_id: string | null;
  purchase_order_id: string | null;
  invoice_date: string;
  payment_method: PaymentMethod;
  subtotal: string;
  shipping_cost: string;
  total_amount: string;
  status: DocumentStatus;
  void_reason: string | null;
  items: Array<{
    id: string;
    item_id: string;
    description: string;
    quantity: number;
    unit_price: string;
    allocated_shipping: string;
    effective_unit_hpp: string;
    line_total: string;
  }>;
  created_at: string;
}

export interface DownPaymentNote {
  id: string;
  dp_number: string;
  ticket_id: string;
  customer_id: string;
  amount: string;
  payment_method: PaymentMethod;
  status: DPStatus;
  applied_invoice_id: string | null;
  refund_amount: string;
  check_fee_amount: string;
  settlement_notes: string | null;
  settled_at: string | null;
  created_at: string;
}

export interface SalesInvoice {
  id: string;
  invoice_number: string;
  ticket_id: string | null;
  customer_id: string;
  warranty_qr_code: string;
  service_subtotal: string;
  parts_subtotal: string;
  discount_amount: string;
  grand_total: string;
  dp_deducted_amount: string;
  net_payable_amount: string;
  paid_amount: string;
  receivable_amount: string;
  total_hpp: string;
  interruption_reason_snapshot: string | null;
  status: SalesInvoiceStatus;
  void_reason: string | null;
  items: Array<{
    id: string;
    item_type: SalesItemType;
    item_id: string | null;
    description: string;
    quantity: number;
    unit_price: string;
    unit_hpp: string;
    line_total: string;
    warranty_days: number;
    warranty_expires_at: string | null;
  }>;
  payment_splits: Array<{
    id: string;
    payment_method: PaymentMethod;
    amount: string;
    reference_number: string | null;
    paid_at: string;
  }>;
  created_at: string;
}

export interface StockOpname {
  id: string;
  opname_number: string;
  status: StockOpnameStatus;
  notes: string | null;
  created_by_id: string;
  approved_by_id: string | null;
  approved_at: string | null;
  lines: Array<{
    id: string;
    item_id: string;
    system_qty: number;
    physical_qty: number;
    variance_qty: number;
    unit_hpp_snapshot: string;
    notes: string | null;
  }>;
  created_at: string;
}

export interface RecurringExpense {
  id: string;
  name: string;
  due_day_of_month: number;
  reminder_days_before: number;
  estimated_amount: string;
  item_id: string;
  expense_account_id: string;
  last_reminded_at: string | null;
  last_paid_period: string | null;
  is_active: boolean;
}

export interface CashBankBalanceRow {
  id: string;
  code: string;
  name: string;
  opening_balance: string;
  total_debit: string;
  total_credit: string;
  current_balance: string;
  is_active: boolean;
}

export type PayrollCategory = "GAJI" | "HONOR" | "UANG_MAKAN";

export interface PayrollPayment {
  id: string;
  journal_number: string;
  entry_date: string;
  category: PayrollCategory;
  recipient_name: string;
  amount: string;
  account_code: string;
  account_name: string;
  description: string;
  created_at: string;
}

export interface SelfTestCaseResult {
  code: string;
  module: string;
  title: string;
  formula: string;
  expected: string;
  actual: string;
  details: string;
  passed: boolean;
  duration_ms: number;
}

export interface SelfTestRunResponse {
  executed_at: string;
  database_isolated: boolean;
  total_tests: number;
  passed: number;
  failed: number;
  all_passed: boolean;
  total_duration_ms: number;
  cases: SelfTestCaseResult[];
}

export interface ChartOfAccount {
  id: string;
  code: string;
  name: string;
  account_type: AccountType;
  normal_balance: NormalBalance;
  parent_id: string | null;
  is_system_account: boolean;
  is_cash_or_bank: boolean;
  opening_balance: string;
  is_active: boolean;
}

export interface JournalEntry {
  id: string;
  journal_number: string;
  entry_date: string;
  description: string;
  reference_type: string;
  reference_id: string | null;
  is_reversal: boolean;
  reversed_entry_id: string | null;
  is_posted: boolean;
  lines: Array<{
    id: string;
    account_id: string;
    debit: string;
    credit: string;
    memo: string | null;
  }>;
  created_at: string;
}

export interface TrialBalanceRow {
  account_code: string;
  account_name: string;
  account_type: AccountType;
  normal_balance: NormalBalance;
  total_debit: string;
  total_credit: string;
  balance: string;
}

export interface GrossMarginReport {
  start_date: string | null;
  end_date: string | null;
  service_revenue: string;
  sparepart_revenue: string;
  check_fee_revenue: string;
  total_revenue: string;
  total_cogs: string;
  gross_profit: string;
}

export interface IncomeStatementReport {
  start_date: string | null;
  end_date: string | null;
  total_revenue: string;
  total_cogs: string;
  gross_profit: string;
  total_operating_expense: string;
  net_profit: string;
  breakdown: TrialBalanceRow[];
}

export interface CashFlowReport {
  start_date: string | null;
  end_date: string | null;
  cash_in: string;
  cash_out: string;
  net_cash_flow: string;
  accounts: TrialBalanceRow[];
}

export interface BalanceSheetReport {
  as_of_date: string;
  total_assets: string;
  total_liabilities: string;
  total_equity: string;
  current_period_net_profit: string;
  is_balanced: boolean;
  rows: TrialBalanceRow[];
}

export interface AuditLog {
  id: string;
  actor_id: string | null;
  actor_role: string;
  action: string;
  entity_type: string;
  entity_id: string | null;
  reason: string | null;
  before_data: Record<string, unknown> | null;
  after_data: Record<string, unknown> | null;
  node_origin: string;
  created_at: string;
}

export interface AIStatusResponse {
  ollama_status: string;
  ollama_model: string;
  gemini_configured: boolean;
  gemini_model: string;
}

export interface OwnerFinanceQueryResponse {
  provider: "OLLAMA" | "GEMINI";
  status: string;
  answer: string;
  metrics_snapshot: Record<string, string>;
  cached: boolean;
}

export interface CloudAIResponse {
  provider: "OLLAMA" | "GEMINI";
  task_type: string;
  sanitized_prompt: string;
  response_text: string;
  cached: boolean;
  hit_count: number;
}
