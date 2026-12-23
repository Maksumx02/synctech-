# Entity Relationship Diagram (ERD) — SynchTech Solution Accounting v2.0

Skema DDL PostgreSQL resmi berada di [backend/schema.sql](../backend/schema.sql) dan model ORM di `backend/app/models/`.

## Konvensi Global
- **Primary Key:** `UUID v4` (anti-bentrok saat sinkronisasi 2-arah `PC <-> GW`).
- **Node Prefix:** `PC-` (PC Server Utama) / `GW-` (Mini Gateway 24/7).
- **Nilai Uang:** `NUMERIC(15, 2)` (`Decimal` di Python — tidak pernah memakai `float` untuk jurnal).
- **Sinkronisasi:** `node_origin`, `sync_status ('PENDING' | 'SYNCED')`, `synced_at`, `created_at`, `updated_at`.
- **Append-Only Immutable Tables:** `audit_logs`, `stock_movements`, `ticket_status_histories`.

## Diagram Relasi Inti

```mermaid
erDiagram
    USERS ||--o{ SERVICE_TICKETS : "menerima / mengerjakan"
    USERS ||--o{ TICKET_STATUS_HISTORIES : "mengubah status"
    USERS ||--o{ AUDIT_LOGS : "pelaku"

    CUSTOMERS ||--o{ CUSTOMER_DEVICES : "memiliki unit"
    CUSTOMERS ||--o{ SERVICE_TICKETS : "mengajukan"
    CUSTOMERS ||--o{ SALES_INVOICES : "ditagih"
    CUSTOMERS ||--o{ DOWN_PAYMENT_NOTES : "membayar DP"

    SUPPLIERS ||--o{ PURCHASE_ORDERS : "dipesan ke"
    SUPPLIERS ||--o{ PURCHASE_INVOICES : "pemasok"

    MASTER_BRANDS ||--o{ CUSTOMER_DEVICES : "merk"
    MASTER_BRANDS ||--o{ ITEMS : "merk"
    MASTER_DEVICE_TYPES ||--o{ CUSTOMER_DEVICES : "jenis perangkat"
    MASTER_CATEGORIES ||--o{ CATEGORY_PARAMETER_DEFINITIONS : "parameter terkunci"
    MASTER_CATEGORIES ||--o{ ITEMS : "kategori"

    CUSTOMER_DEVICES ||--o{ SERVICE_TICKETS : "riwayat lintas tahun"
    SERVICE_TICKETS ||--o{ TICKET_STATUS_HISTORIES : "timeline kronologis"
    SERVICE_TICKETS ||--o{ TICKET_PART_REQUESTS : "meminta part"
    SERVICE_TICKETS ||--o{ TICKET_PART_USAGES : "memakai part"
    SERVICE_TICKETS ||--o{ DOWN_PAYMENT_NOTES : "terikat DP"
    SERVICE_TICKETS ||--o{ SALES_INVOICES : "dilunasi via"

    ITEMS ||--o{ SPAREPART_UNIT_QRS : "stiker QR unit"
    ITEMS ||--o{ STOCK_MOVEMENTS : "mutasi append-only"
    ITEMS ||--o{ PURCHASE_INVOICE_ITEMS : "dibeli"
    ITEMS ||--o{ SALES_INVOICE_ITEMS : "dijual"

    PURCHASE_ORDERS ||--o{ PURCHASE_ORDER_ITEMS : "baris PO"
    PURCHASE_INVOICES ||--o{ PURCHASE_INVOICE_ITEMS : "baris faktur beli"
    SALES_INVOICES ||--o{ SALES_INVOICE_ITEMS : "baris faktur jual"
    SALES_INVOICES ||--o{ PAYMENT_SPLITS : "pembayaran split / AR"

    CHART_OF_ACCOUNTS ||--o{ JOURNAL_LINES : "dibukukan"
    JOURNAL_ENTRIES ||--o{ JOURNAL_LINES : "SUM D == SUM K"
```

## Pengelompokan Tabel

| Kelompok | Tabel | Fungsi Utama |
|---|---|---|
| Akun & Audit | `users`, `audit_logs` | RBAC 5 role, kartu QR + PIN, catatan anti-hapus |
| Master Data | `master_brands`, `master_device_types`, `master_categories`, `category_parameter_definitions`, `customers`, `suppliers`, `customer_devices` | Dropdown terkunci, dual-role kontak + QRIS, stiker unit persisten (`DEV-...`) |
| Persediaan | `items`, `sparepart_unit_qrs`, `stock_movements`, `stock_opnames`, `stock_opname_lines` | 3 entitas barang, QR unik per sparepart, mutasi append-only |
| Operasional Servis | `service_tickets`, `ticket_status_histories`, `ticket_part_requests`, `ticket_part_usages` | Tanda terima, `estimated_due_at`, timeline kronologis, SOP Gatekeeper, reserve/unreserve |
| Transaksi | `purchase_orders`, `purchase_order_items`, `purchase_invoices`, `purchase_invoice_items`, `down_payment_notes`, `sales_invoices`, `sales_invoice_items`, `payment_splits`, `recurring_expense_schedules` | Multi-item beli/jual, ongkir HPP proporsional, Auto-Potong DP, split payment/AR, jadwal rutin H-3 |
| Akuntansi | `chart_of_accounts`, `journal_entries`, `journal_lines`, `daily_closing_logs` | CoA (termasuk `6-201..6-203`), jurnal double-entry seimbang, tutup buku harian |
| Sinkronisasi & AI | `sync_watermarks`, `ai_response_cache` | Penanda delta sync `PC <-> GW` & cache respons Gemini tersanitasi |
