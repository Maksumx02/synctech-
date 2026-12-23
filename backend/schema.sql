-- ============================================================================
-- SynchTech Solution Accounting — Master Blueprint Final v2.0
-- DDL PostgreSQL 16 + Triggers + Pre-loaded CoA, Consumables & Rutin Bulanan
-- ============================================================================
-- Catatan Arsitektur:
--   1. Seluruh PK menggunakan UUID v4 (gen_random_uuid()) agar bebas tabrakan
--      antara Node 1 (PC Server) dan Node 2 (Mini Gateway).
--   2. Semua entitas transaksi & master memiliki node_origin, sync_status,
--      synced_at, created_at, updated_at untuk sinkronisasi 2-arah idempoten.
--   3. audit_logs & stock_movements bersifat immutable / append-only.
--   4. journal_entries & journal_lines dijaga seimbang (SUM Debit = SUM Kredit)
--      melalui CONSTRAINT TRIGGER DEFERRABLE INITIALLY DEFERRED.
-- ============================================================================

CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- ----------------------------------------------------------------------------
-- 1. FUNGSI TRIGGER INFRASTRUKTUR
-- ----------------------------------------------------------------------------

CREATE OR REPLACE FUNCTION fn_set_updated_at()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    NEW.updated_at := NOW();
    RETURN NEW;
END;
$$;

CREATE OR REPLACE FUNCTION fn_prevent_audit_log_mutation()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'audit_logs bersifat immutable dan tidak dapat dihapus.';
    END IF;

    IF TG_OP = 'UPDATE' THEN
        IF NEW.id IS DISTINCT FROM OLD.id
           OR NEW.actor_id IS DISTINCT FROM OLD.actor_id
           OR NEW.actor_role IS DISTINCT FROM OLD.actor_role
           OR NEW.action IS DISTINCT FROM OLD.action
           OR NEW.entity_type IS DISTINCT FROM OLD.entity_type
           OR NEW.entity_id IS DISTINCT FROM OLD.entity_id
           OR NEW.reason IS DISTINCT FROM OLD.reason
           OR NEW.before_data IS DISTINCT FROM OLD.before_data
           OR NEW.after_data IS DISTINCT FROM OLD.after_data
           OR NEW.ip_address IS DISTINCT FROM OLD.ip_address
           OR NEW.node_origin IS DISTINCT FROM OLD.node_origin
           OR NEW.created_at IS DISTINCT FROM OLD.created_at THEN
            RAISE EXCEPTION 'audit_logs bersifat immutable; hanya sync_status/synced_at yang boleh diperbarui.';
        END IF;
    END IF;

    RETURN NEW;
END;
$$;

CREATE OR REPLACE FUNCTION fn_prevent_stock_movement_mutation()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'stock_movements bersifat append-only dan tidak dapat dihapus.';
    END IF;

    IF TG_OP = 'UPDATE' THEN
        IF NEW.id IS DISTINCT FROM OLD.id
           OR NEW.item_id IS DISTINCT FROM OLD.item_id
           OR NEW.movement_type IS DISTINCT FROM OLD.movement_type
           OR NEW.qty_delta IS DISTINCT FROM OLD.qty_delta
           OR NEW.reserved_delta IS DISTINCT FROM OLD.reserved_delta
           OR NEW.unit_cost_hpp IS DISTINCT FROM OLD.unit_cost_hpp
           OR NEW.reference_type IS DISTINCT FROM OLD.reference_type
           OR NEW.reference_id IS DISTINCT FROM OLD.reference_id
           OR NEW.notes IS DISTINCT FROM OLD.notes
           OR NEW.created_by_id IS DISTINCT FROM OLD.created_by_id
           OR NEW.node_origin IS DISTINCT FROM OLD.node_origin
           OR NEW.created_at IS DISTINCT FROM OLD.created_at THEN
            RAISE EXCEPTION 'stock_movements bersifat append-only; hanya sync_status/synced_at yang boleh diperbarui.';
        END IF;
    END IF;

    RETURN NEW;
END;
$$;

CREATE OR REPLACE FUNCTION fn_apply_stock_movement_to_item()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_entity_type VARCHAR(24);
BEGIN
    SELECT entity_type INTO v_entity_type
    FROM items
    WHERE id = NEW.item_id
    FOR UPDATE;

    IF v_entity_type IS NULL THEN
        RAISE EXCEPTION 'Item % tidak ditemukan untuk stock_movement %.', NEW.item_id, NEW.id;
    END IF;

    IF v_entity_type <> 'BARANG_DAGANG' THEN
        RAISE EXCEPTION 'Mutasi stok hanya diperbolehkan untuk BARANG_DAGANG (item: %, tipe: %).', NEW.item_id, v_entity_type;
    END IF;

    UPDATE items
    SET stock_on_hand = stock_on_hand + NEW.qty_delta,
        stock_reserved = stock_reserved + NEW.reserved_delta,
        updated_at = NOW()
    WHERE id = NEW.item_id;

    RETURN NEW;
END;
$$;

CREATE OR REPLACE FUNCTION fn_prevent_posted_journal_entry_mutation()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    IF TG_OP = 'DELETE' AND OLD.is_posted THEN
        RAISE EXCEPTION 'Jurnal yang sudah posted tidak dapat dihapus; gunakan jurnal pembalik (Void/Retur).';
    END IF;

    IF TG_OP = 'UPDATE' AND OLD.is_posted THEN
        IF NEW.id IS DISTINCT FROM OLD.id
           OR NEW.journal_number IS DISTINCT FROM OLD.journal_number
           OR NEW.entry_date IS DISTINCT FROM OLD.entry_date
           OR NEW.description IS DISTINCT FROM OLD.description
           OR NEW.reference_type IS DISTINCT FROM OLD.reference_type
           OR NEW.reference_id IS DISTINCT FROM OLD.reference_id
           OR NEW.is_reversal IS DISTINCT FROM OLD.is_reversal
           OR NEW.reversed_entry_id IS DISTINCT FROM OLD.reversed_entry_id
           OR NEW.is_posted IS DISTINCT FROM OLD.is_posted
           OR NEW.created_by_id IS DISTINCT FROM OLD.created_by_id
           OR NEW.node_origin IS DISTINCT FROM OLD.node_origin
           OR NEW.created_at IS DISTINCT FROM OLD.created_at THEN
            RAISE EXCEPTION 'Jurnal posted bersifat immutable; koreksi wajib melalui Void/Retur.';
        END IF;
    END IF;

    IF TG_OP = 'DELETE' THEN
        RETURN OLD;
    END IF;
    RETURN NEW;
END;
$$;

CREATE OR REPLACE FUNCTION fn_prevent_posted_journal_line_mutation()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_is_posted BOOLEAN;
BEGIN
    SELECT is_posted INTO v_is_posted
    FROM journal_entries
    WHERE id = OLD.journal_entry_id;

    IF COALESCE(v_is_posted, FALSE) THEN
        IF TG_OP = 'DELETE' THEN
            RAISE EXCEPTION 'Baris jurnal posted tidak dapat dihapus; gunakan jurnal pembalik.';
        END IF;

        IF NEW.id IS DISTINCT FROM OLD.id
           OR NEW.journal_entry_id IS DISTINCT FROM OLD.journal_entry_id
           OR NEW.account_id IS DISTINCT FROM OLD.account_id
           OR NEW.debit IS DISTINCT FROM OLD.debit
           OR NEW.credit IS DISTINCT FROM OLD.credit
           OR NEW.memo IS DISTINCT FROM OLD.memo
           OR NEW.node_origin IS DISTINCT FROM OLD.node_origin
           OR NEW.created_at IS DISTINCT FROM OLD.created_at THEN
            RAISE EXCEPTION 'Baris jurnal posted bersifat immutable; koreksi wajib melalui Void/Retur.';
        END IF;
    END IF;

    IF TG_OP = 'DELETE' THEN
        RETURN OLD;
    END IF;
    RETURN NEW;
END;
$$;

CREATE OR REPLACE FUNCTION fn_check_journal_balance()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_entry_id UUID;
    v_is_posted BOOLEAN;
    v_total_debit NUMERIC(15, 2);
    v_total_credit NUMERIC(15, 2);
    v_line_count INTEGER;
BEGIN
    IF TG_TABLE_NAME = 'journal_entries' THEN
        v_entry_id := NEW.id;
    ELSE
        v_entry_id := COALESCE(NEW.journal_entry_id, OLD.journal_entry_id);
    END IF;

    SELECT is_posted INTO v_is_posted
    FROM journal_entries
    WHERE id = v_entry_id;

    IF NOT COALESCE(v_is_posted, FALSE) THEN
        RETURN NULL;
    END IF;

    SELECT COUNT(*), COALESCE(SUM(debit), 0), COALESCE(SUM(credit), 0)
    INTO v_line_count, v_total_debit, v_total_credit
    FROM journal_lines
    WHERE journal_entry_id = v_entry_id;

    IF v_line_count < 2 THEN
        RAISE EXCEPTION 'Jurnal % wajib memiliki minimal 2 baris detail (debit & kredit).', v_entry_id;
    END IF;

    IF v_total_debit <= 0 OR v_total_debit <> v_total_credit THEN
        RAISE EXCEPTION 'Jurnal % tidak seimbang: SUM(debit)=% <> SUM(credit)=%.',
            v_entry_id, v_total_debit, v_total_credit;
    END IF;

    RETURN NULL;
END;
$$;

-- ----------------------------------------------------------------------------
-- 2. TABEL PENGGUNA RBAC & IMMUTABLE AUDIT LOG
-- ----------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    username VARCHAR(64) NOT NULL UNIQUE,
    full_name VARCHAR(120) NOT NULL,
    role VARCHAR(20) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    qr_card_token VARCHAR(96) NOT NULL UNIQUE,
    pin_hash VARCHAR(255) NOT NULL,
    telegram_chat_id VARCHAR(64),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    last_login_at TIMESTAMPTZ,
    node_origin VARCHAR(10) NOT NULL DEFAULT 'PC',
    sync_status VARCHAR(16) NOT NULL DEFAULT 'PENDING',
    synced_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_users_valid_user_role CHECK (role IN ('TEKNISI', 'ADMIN_KASIR', 'SPV', 'MANAGER', 'OWNER')),
    CONSTRAINT ck_users_valid_node_origin CHECK (node_origin IN ('PC', 'GW')),
    CONSTRAINT ck_users_valid_sync_status CHECK (sync_status IN ('PENDING', 'SYNCED'))
);

CREATE INDEX IF NOT EXISTS ix_users_role ON users (role);
CREATE INDEX IF NOT EXISTS ix_users_telegram_chat_id ON users (telegram_chat_id);
CREATE INDEX IF NOT EXISTS ix_users_sync_status ON users (sync_status);
CREATE INDEX IF NOT EXISTS ix_users_updated_at ON users (updated_at);

CREATE TABLE IF NOT EXISTS audit_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    actor_id UUID REFERENCES users (id) ON DELETE RESTRICT,
    actor_role VARCHAR(20) NOT NULL,
    action VARCHAR(80) NOT NULL,
    entity_type VARCHAR(64) NOT NULL,
    entity_id UUID,
    reason TEXT,
    before_data JSONB,
    after_data JSONB,
    ip_address VARCHAR(64),
    node_origin VARCHAR(10) NOT NULL DEFAULT 'PC',
    sync_status VARCHAR(16) NOT NULL DEFAULT 'PENDING',
    synced_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_audit_logs_valid_actor_role CHECK (actor_role IN ('TEKNISI', 'ADMIN_KASIR', 'SPV', 'MANAGER', 'OWNER', 'SYSTEM')),
    CONSTRAINT ck_audit_logs_valid_node_origin CHECK (node_origin IN ('PC', 'GW')),
    CONSTRAINT ck_audit_logs_valid_sync_status CHECK (sync_status IN ('PENDING', 'SYNCED'))
);

CREATE INDEX IF NOT EXISTS ix_audit_logs_actor_id ON audit_logs (actor_id);
CREATE INDEX IF NOT EXISTS ix_audit_logs_action ON audit_logs (action);
CREATE INDEX IF NOT EXISTS ix_audit_logs_entity_type ON audit_logs (entity_type);
CREATE INDEX IF NOT EXISTS ix_audit_logs_entity_id ON audit_logs (entity_id);
CREATE INDEX IF NOT EXISTS ix_audit_logs_created_at ON audit_logs (created_at);
CREATE INDEX IF NOT EXISTS ix_audit_logs_sync_status ON audit_logs (sync_status);

-- ----------------------------------------------------------------------------
-- 3. MASTER DATA TERKUNCI (MERK, KATEGORI, PARAMETER, PELANGGAN, SUPPLIER)
-- ----------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS master_brands (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name VARCHAR(80) NOT NULL UNIQUE,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_by_id UUID REFERENCES users (id) ON DELETE RESTRICT,
    node_origin VARCHAR(10) NOT NULL DEFAULT 'PC',
    sync_status VARCHAR(16) NOT NULL DEFAULT 'PENDING',
    synced_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_master_brands_valid_node_origin CHECK (node_origin IN ('PC', 'GW')),
    CONSTRAINT ck_master_brands_valid_sync_status CHECK (sync_status IN ('PENDING', 'SYNCED'))
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_master_brands_name_lower ON master_brands (LOWER(TRIM(name)));
CREATE INDEX IF NOT EXISTS ix_master_brands_sync_status ON master_brands (sync_status);
CREATE INDEX IF NOT EXISTS ix_master_brands_updated_at ON master_brands (updated_at);

CREATE TABLE IF NOT EXISTS master_categories (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name VARCHAR(100) NOT NULL UNIQUE,
    entity_type VARCHAR(24) NOT NULL,
    operational_subtype VARCHAR(20),
    is_sparepart BOOLEAN NOT NULL DEFAULT FALSE,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_by_id UUID REFERENCES users (id) ON DELETE RESTRICT,
    node_origin VARCHAR(10) NOT NULL DEFAULT 'PC',
    sync_status VARCHAR(16) NOT NULL DEFAULT 'PENDING',
    synced_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_master_categories_valid_entity_type CHECK (entity_type IN ('BARANG_DAGANG', 'BARANG_OPERASIONAL', 'BARANG_SERVIS')),
    CONSTRAINT ck_master_categories_valid_operational_subtype CHECK (operational_subtype IS NULL OR operational_subtype IN ('RUTIN_BULANAN', 'CONSUMABLE')),
    CONSTRAINT ck_master_categories_operational_subtype_matches_entity CHECK (
        (entity_type = 'BARANG_OPERASIONAL' AND operational_subtype IS NOT NULL)
        OR (entity_type <> 'BARANG_OPERASIONAL' AND operational_subtype IS NULL)
    ),
    CONSTRAINT ck_master_categories_valid_node_origin CHECK (node_origin IN ('PC', 'GW')),
    CONSTRAINT ck_master_categories_valid_sync_status CHECK (sync_status IN ('PENDING', 'SYNCED'))
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_master_categories_name_lower ON master_categories (LOWER(TRIM(name)));
CREATE INDEX IF NOT EXISTS ix_master_categories_entity_type ON master_categories (entity_type);
CREATE INDEX IF NOT EXISTS ix_master_categories_sync_status ON master_categories (sync_status);

CREATE TABLE IF NOT EXISTS category_parameter_definitions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    category_id UUID NOT NULL REFERENCES master_categories (id) ON DELETE CASCADE,
    param_order INTEGER NOT NULL,
    param_name VARCHAR(64) NOT NULL,
    allowed_values JSONB NOT NULL,
    is_required BOOLEAN NOT NULL DEFAULT TRUE,
    format_template VARCHAR(40) NOT NULL DEFAULT '{value}',
    node_origin VARCHAR(10) NOT NULL DEFAULT 'PC',
    sync_status VARCHAR(16) NOT NULL DEFAULT 'PENDING',
    synced_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_cat_param_order UNIQUE (category_id, param_order),
    CONSTRAINT ck_category_parameter_definitions_positive_param_order CHECK (param_order >= 1),
    CONSTRAINT ck_category_parameter_definitions_valid_node_origin CHECK (node_origin IN ('PC', 'GW')),
    CONSTRAINT ck_category_parameter_definitions_valid_sync_status CHECK (sync_status IN ('PENDING', 'SYNCED'))
);

CREATE INDEX IF NOT EXISTS ix_cat_param_defs_category_id ON category_parameter_definitions (category_id);

CREATE TABLE IF NOT EXISTS customers (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    customer_code VARCHAR(32) NOT NULL UNIQUE,
    full_name VARCHAR(120) NOT NULL,
    phone VARCHAR(32) NOT NULL,
    address TEXT,
    is_corporate BOOLEAN NOT NULL DEFAULT FALSE,
    credit_limit NUMERIC(15, 2) NOT NULL DEFAULT 0.00,
    qris_payload TEXT,
    linked_supplier_id UUID,
    notes TEXT,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    node_origin VARCHAR(10) NOT NULL DEFAULT 'PC',
    sync_status VARCHAR(16) NOT NULL DEFAULT 'PENDING',
    synced_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_customers_non_negative_credit_limit CHECK (credit_limit >= 0),
    CONSTRAINT ck_customers_valid_node_origin CHECK (node_origin IN ('PC', 'GW')),
    CONSTRAINT ck_customers_valid_sync_status CHECK (sync_status IN ('PENDING', 'SYNCED'))
);

CREATE INDEX IF NOT EXISTS ix_customers_full_name ON customers (full_name);
CREATE INDEX IF NOT EXISTS ix_customers_phone ON customers (phone);
CREATE INDEX IF NOT EXISTS ix_customers_sync_status ON customers (sync_status);

CREATE TABLE IF NOT EXISTS suppliers (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    supplier_code VARCHAR(32) NOT NULL UNIQUE,
    name VARCHAR(120) NOT NULL,
    phone VARCHAR(32),
    address TEXT,
    bank_account VARCHAR(120),
    qris_payload TEXT,
    notes TEXT,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    node_origin VARCHAR(10) NOT NULL DEFAULT 'PC',
    sync_status VARCHAR(16) NOT NULL DEFAULT 'PENDING',
    synced_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_suppliers_valid_node_origin CHECK (node_origin IN ('PC', 'GW')),
    CONSTRAINT ck_suppliers_valid_sync_status CHECK (sync_status IN ('PENDING', 'SYNCED'))
);

CREATE INDEX IF NOT EXISTS ix_suppliers_name ON suppliers (name);
CREATE INDEX IF NOT EXISTS ix_suppliers_sync_status ON suppliers (sync_status);

-- ----------------------------------------------------------------------------
-- 4. AKUNTANSI DOUBLE-ENTRY (COA, JURNAL, TUTUP BUKU HARIAN)
-- ----------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS chart_of_accounts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    code VARCHAR(20) NOT NULL UNIQUE,
    name VARCHAR(120) NOT NULL,
    account_type VARCHAR(16) NOT NULL,
    normal_balance VARCHAR(10) NOT NULL,
    parent_id UUID REFERENCES chart_of_accounts (id) ON DELETE RESTRICT,
    is_system_account BOOLEAN NOT NULL DEFAULT TRUE,
    is_cash_or_bank BOOLEAN NOT NULL DEFAULT FALSE,
    opening_balance NUMERIC(15, 2) NOT NULL DEFAULT 0.00,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    node_origin VARCHAR(10) NOT NULL DEFAULT 'PC',
    sync_status VARCHAR(16) NOT NULL DEFAULT 'PENDING',
    synced_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_chart_of_accounts_valid_account_type CHECK (account_type IN ('ASSET', 'LIABILITY', 'EQUITY', 'REVENUE', 'EXPENSE', 'COGS')),
    CONSTRAINT ck_chart_of_accounts_valid_normal_balance CHECK (normal_balance IN ('DEBIT', 'CREDIT')),
    CONSTRAINT ck_chart_of_accounts_valid_node_origin CHECK (node_origin IN ('PC', 'GW')),
    CONSTRAINT ck_chart_of_accounts_valid_sync_status CHECK (sync_status IN ('PENDING', 'SYNCED'))
);

CREATE INDEX IF NOT EXISTS ix_coa_account_type ON chart_of_accounts (account_type);

CREATE TABLE IF NOT EXISTS journal_entries (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    journal_number VARCHAR(48) NOT NULL UNIQUE,
    entry_date DATE NOT NULL,
    description TEXT NOT NULL,
    reference_type VARCHAR(32) NOT NULL,
    reference_id UUID,
    is_reversal BOOLEAN NOT NULL DEFAULT FALSE,
    reversed_entry_id UUID REFERENCES journal_entries (id) ON DELETE RESTRICT,
    is_posted BOOLEAN NOT NULL DEFAULT TRUE,
    created_by_id UUID NOT NULL REFERENCES users (id) ON DELETE RESTRICT,
    node_origin VARCHAR(10) NOT NULL DEFAULT 'PC',
    sync_status VARCHAR(16) NOT NULL DEFAULT 'PENDING',
    synced_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_journal_entries_valid_reference_type CHECK (reference_type IN (
        'NOTA_DP', 'FAKTUR_BELI_SPAREPART', 'FAKTUR_BELI_OPERASIONAL',
        'FAKTUR_JUAL', 'BATAL_SERVIS_DP', 'VOID_REVERSAL', 'STOCK_OPNAME',
        'OPENING_BALANCE', 'AR_PAYMENT', 'AP_PAYMENT', 'CASH_TRANSFER', 'PAYROLL_EXPENSE'
    )),
    CONSTRAINT ck_journal_entries_valid_node_origin CHECK (node_origin IN ('PC', 'GW')),
    CONSTRAINT ck_journal_entries_valid_sync_status CHECK (sync_status IN ('PENDING', 'SYNCED'))
);

CREATE INDEX IF NOT EXISTS ix_journal_entries_entry_date ON journal_entries (entry_date);
CREATE INDEX IF NOT EXISTS ix_journal_entries_reference_type ON journal_entries (reference_type);
CREATE INDEX IF NOT EXISTS ix_journal_entries_reference_id ON journal_entries (reference_id);
CREATE INDEX IF NOT EXISTS ix_journal_entries_sync_status ON journal_entries (sync_status);

CREATE TABLE IF NOT EXISTS journal_lines (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    journal_entry_id UUID NOT NULL REFERENCES journal_entries (id) ON DELETE RESTRICT,
    account_id UUID NOT NULL REFERENCES chart_of_accounts (id) ON DELETE RESTRICT,
    debit NUMERIC(15, 2) NOT NULL DEFAULT 0.00,
    credit NUMERIC(15, 2) NOT NULL DEFAULT 0.00,
    memo VARCHAR(255),
    node_origin VARCHAR(10) NOT NULL DEFAULT 'PC',
    sync_status VARCHAR(16) NOT NULL DEFAULT 'PENDING',
    synced_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_journal_lines_non_negative_amounts CHECK (debit >= 0 AND credit >= 0),
    CONSTRAINT ck_journal_lines_exclusive_debit_or_credit CHECK ((debit > 0 AND credit = 0) OR (credit > 0 AND debit = 0)),
    CONSTRAINT ck_journal_lines_valid_node_origin CHECK (node_origin IN ('PC', 'GW')),
    CONSTRAINT ck_journal_lines_valid_sync_status CHECK (sync_status IN ('PENDING', 'SYNCED'))
);

CREATE INDEX IF NOT EXISTS ix_journal_lines_entry_id ON journal_lines (journal_entry_id);
CREATE INDEX IF NOT EXISTS ix_journal_lines_account_id ON journal_lines (account_id);

CREATE TABLE IF NOT EXISTS daily_closing_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    closing_date DATE NOT NULL UNIQUE,
    total_revenue NUMERIC(15, 2) NOT NULL DEFAULT 0.00,
    total_cogs NUMERIC(15, 2) NOT NULL DEFAULT 0.00,
    total_operating_expense NUMERIC(15, 2) NOT NULL DEFAULT 0.00,
    net_profit NUMERIC(15, 2) NOT NULL DEFAULT 0.00,
    total_dp_received NUMERIC(15, 2) NOT NULL DEFAULT 0.00,
    total_dp_refunded NUMERIC(15, 2) NOT NULL DEFAULT 0.00,
    tickets_closed_count INTEGER NOT NULL DEFAULT 0,
    summary_payload JSONB,
    sent_to_owner_at TIMESTAMPTZ,
    node_origin VARCHAR(10) NOT NULL DEFAULT 'PC',
    sync_status VARCHAR(16) NOT NULL DEFAULT 'PENDING',
    synced_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_daily_closing_logs_non_negative_ticket_count CHECK (tickets_closed_count >= 0),
    CONSTRAINT ck_daily_closing_logs_valid_node_origin CHECK (node_origin IN ('PC', 'GW')),
    CONSTRAINT ck_daily_closing_logs_valid_sync_status CHECK (sync_status IN ('PENDING', 'SYNCED'))
);

-- ----------------------------------------------------------------------------
-- 5. INVENTARIS (ITEMS 3 ENTITAS)
-- ----------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS items (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    sku VARCHAR(48) NOT NULL UNIQUE,
    entity_type VARCHAR(24) NOT NULL,
    operational_subtype VARCHAR(20),
    category_id UUID NOT NULL REFERENCES master_categories (id) ON DELETE RESTRICT,
    brand_id UUID REFERENCES master_brands (id) ON DELETE RESTRICT,
    series_spec VARCHAR(160) NOT NULL,
    locked_params JSONB NOT NULL DEFAULT '{}'::jsonb,
    standardized_name VARCHAR(255) NOT NULL,
    unit VARCHAR(24) NOT NULL DEFAULT 'pcs',
    hpp_average NUMERIC(15, 2) NOT NULL DEFAULT 0.00,
    default_sell_price NUMERIC(15, 2) NOT NULL DEFAULT 0.00,
    default_warranty_days INTEGER NOT NULL DEFAULT 30,
    stock_on_hand INTEGER NOT NULL DEFAULT 0,
    stock_reserved INTEGER NOT NULL DEFAULT 0,
    min_stock_alert INTEGER NOT NULL DEFAULT 0,
    default_expense_account_id UUID REFERENCES chart_of_accounts (id) ON DELETE RESTRICT,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    node_origin VARCHAR(10) NOT NULL DEFAULT 'PC',
    sync_status VARCHAR(16) NOT NULL DEFAULT 'PENDING',
    synced_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_items_valid_entity_type CHECK (entity_type IN ('BARANG_DAGANG', 'BARANG_OPERASIONAL', 'BARANG_SERVIS')),
    CONSTRAINT ck_items_valid_operational_subtype CHECK (operational_subtype IS NULL OR operational_subtype IN ('RUTIN_BULANAN', 'CONSUMABLE')),
    CONSTRAINT ck_items_operational_subtype_matches_entity CHECK (
        (entity_type = 'BARANG_OPERASIONAL' AND operational_subtype IS NOT NULL)
        OR (entity_type <> 'BARANG_OPERASIONAL' AND operational_subtype IS NULL)
    ),
    CONSTRAINT ck_items_non_negative_hpp CHECK (hpp_average >= 0),
    CONSTRAINT ck_items_non_negative_sell_price CHECK (default_sell_price >= 0),
    CONSTRAINT ck_items_valid_warranty_days CHECK (default_warranty_days IN (0, 7, 30, 90)),
    CONSTRAINT ck_items_valid_stock_quantities CHECK (stock_on_hand >= 0 AND stock_reserved >= 0 AND stock_reserved <= stock_on_hand),
    CONSTRAINT ck_items_non_inventory_zero_stock CHECK (entity_type = 'BARANG_DAGANG' OR (stock_on_hand = 0 AND stock_reserved = 0)),
    CONSTRAINT ck_items_service_item_zero_hpp CHECK (entity_type <> 'BARANG_SERVIS' OR hpp_average = 0),
    CONSTRAINT ck_items_non_negative_min_stock CHECK (min_stock_alert >= 0),
    CONSTRAINT ck_items_valid_node_origin CHECK (node_origin IN ('PC', 'GW')),
    CONSTRAINT ck_items_valid_sync_status CHECK (sync_status IN ('PENDING', 'SYNCED'))
);

CREATE INDEX IF NOT EXISTS ix_items_entity_type ON items (entity_type);
CREATE INDEX IF NOT EXISTS ix_items_category_id ON items (category_id);
CREATE INDEX IF NOT EXISTS ix_items_brand_id ON items (brand_id);
CREATE INDEX IF NOT EXISTS ix_items_standardized_name ON items (standardized_name);
CREATE INDEX IF NOT EXISTS ix_items_sync_status ON items (sync_status);

-- ----------------------------------------------------------------------------
-- 6. TIKET SERVIS & PEMBELIAN
-- ----------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS master_device_types (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name VARCHAR(80) NOT NULL UNIQUE,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_by_id UUID REFERENCES users (id) ON DELETE RESTRICT,
    node_origin VARCHAR(10) NOT NULL DEFAULT 'PC',
    sync_status VARCHAR(16) NOT NULL DEFAULT 'PENDING',
    synced_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_master_device_types_valid_node_origin CHECK (node_origin IN ('PC', 'GW')),
    CONSTRAINT ck_master_device_types_valid_sync_status CHECK (sync_status IN ('PENDING', 'SYNCED'))
);

CREATE TABLE IF NOT EXISTS customer_devices (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    device_code VARCHAR(48) NOT NULL UNIQUE,
    customer_id UUID NOT NULL REFERENCES customers (id) ON DELETE RESTRICT,
    brand_id UUID NOT NULL REFERENCES master_brands (id) ON DELETE RESTRICT,
    device_type_id UUID REFERENCES master_device_types (id) ON DELETE RESTRICT,
    device_model VARCHAR(120) NOT NULL,
    serial_number VARCHAR(120),
    asset_label VARCHAR(120),
    notes TEXT,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    node_origin VARCHAR(10) NOT NULL DEFAULT 'PC',
    sync_status VARCHAR(16) NOT NULL DEFAULT 'PENDING',
    synced_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_customer_devices_valid_node_origin CHECK (node_origin IN ('PC', 'GW')),
    CONSTRAINT ck_customer_devices_valid_sync_status CHECK (sync_status IN ('PENDING', 'SYNCED'))
);

CREATE INDEX IF NOT EXISTS ix_customer_devices_customer_id ON customer_devices (customer_id);
CREATE INDEX IF NOT EXISTS ix_customer_devices_serial_number ON customer_devices (serial_number);
CREATE INDEX IF NOT EXISTS ix_customer_devices_sync_status ON customer_devices (sync_status);

CREATE TABLE IF NOT EXISTS service_tickets (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    ticket_number VARCHAR(48) NOT NULL UNIQUE,
    public_qr_token VARCHAR(96) NOT NULL UNIQUE,
    unit_qr_code VARCHAR(80) NOT NULL UNIQUE,
    receipt_qr_code VARCHAR(80) NOT NULL UNIQUE,
    ticket_type VARCHAR(16) NOT NULL DEFAULT 'REGULER',
    parent_sales_invoice_id UUID, -- FK ditambahkan via ALTER TABLE setelah sales_invoices
    is_under_warranty BOOLEAN NOT NULL DEFAULT FALSE,
    customer_id UUID NOT NULL REFERENCES customers (id) ON DELETE RESTRICT,
    received_by_id UUID NOT NULL REFERENCES users (id) ON DELETE RESTRICT,
    technician_id UUID REFERENCES users (id) ON DELETE RESTRICT,
    claimed_at TIMESTAMPTZ,
    device_id UUID REFERENCES customer_devices (id) ON DELETE RESTRICT,
    device_type_id UUID REFERENCES master_device_types (id) ON DELETE RESTRICT,
    unit_left_at_shop BOOLEAN NOT NULL DEFAULT TRUE,
    brand_id UUID NOT NULL REFERENCES master_brands (id) ON DELETE RESTRICT,
    device_model VARCHAR(120) NOT NULL,
    serial_number VARCHAR(120),
    accessories_included TEXT,
    initial_complaint TEXT NOT NULL,
    physical_condition_notes TEXT,
    status VARCHAR(20) NOT NULL DEFAULT 'MASUK',
    diagnosis_damage TEXT,
    diagnosis_action TEXT,
    diagnosis_ic_location VARCHAR(120),
    diagnosis_notes TEXT,
    diagnosed_at TIMESTAMPTZ,
    estimated_duration VARCHAR(80),
    estimated_due_at TIMESTAMPTZ,
    estimated_service_fee NUMERIC(15, 2) NOT NULL DEFAULT 0.00,
    estimated_part_cost NUMERIC(15, 2) NOT NULL DEFAULT 0.00,
    customer_confirmed_at TIMESTAMPTZ,
    running_test_started_at TIMESTAMPTZ,
    running_test_completed_at TIMESTAMPTZ,
    running_test_duration_minutes INTEGER,
    is_interrupted_finish BOOLEAN NOT NULL DEFAULT FALSE,
    interruption_reason TEXT,
    interrupted_by_id UUID REFERENCES users (id) ON DELETE RESTRICT,
    cancelled_at TIMESTAMPTZ,
    cancellation_reason TEXT,
    completed_at TIMESTAMPTZ,
    node_origin VARCHAR(10) NOT NULL DEFAULT 'PC',
    sync_status VARCHAR(16) NOT NULL DEFAULT 'PENDING',
    synced_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_service_tickets_valid_ticket_type CHECK (ticket_type IN ('REGULER', 'GARANSI_RMA')),
    CONSTRAINT ck_service_tickets_valid_ticket_status CHECK (status IN (
        'MASUK', 'DIKERJAKAN', 'DIAGNOSA', 'MENUNGGU_PART',
        'PERBAIKAN', 'RUNNING_TEST', 'SELESAI', 'LUNAS', 'BATAL'
    )),
    CONSTRAINT ck_service_tickets_sop_running_test_requires_diagnosis CHECK (
        status <> 'RUNNING_TEST' OR (
            diagnosis_damage IS NOT NULL AND length(trim(diagnosis_damage)) > 0 AND
            diagnosis_action IS NOT NULL AND length(trim(diagnosis_action)) > 0 AND
            diagnosis_ic_location IS NOT NULL AND length(trim(diagnosis_ic_location)) > 0
        )
    ),
    CONSTRAINT ck_service_tickets_interrupted_finish_requires_reason CHECK (
        NOT is_interrupted_finish OR (
            interruption_reason IS NOT NULL AND length(trim(interruption_reason)) > 0
        )
    ),
    CONSTRAINT ck_service_tickets_rma_requires_parent_invoice CHECK (
        ticket_type <> 'GARANSI_RMA' OR parent_sales_invoice_id IS NOT NULL
    ),
    CONSTRAINT ck_service_tickets_non_negative_estimates CHECK (estimated_service_fee >= 0 AND estimated_part_cost >= 0),
    CONSTRAINT ck_service_tickets_valid_node_origin CHECK (node_origin IN ('PC', 'GW')),
    CONSTRAINT ck_service_tickets_valid_sync_status CHECK (sync_status IN ('PENDING', 'SYNCED'))
);

CREATE INDEX IF NOT EXISTS ix_service_tickets_customer_id ON service_tickets (customer_id);
CREATE INDEX IF NOT EXISTS ix_service_tickets_technician_id ON service_tickets (technician_id);
CREATE INDEX IF NOT EXISTS ix_service_tickets_status ON service_tickets (status);
CREATE INDEX IF NOT EXISTS ix_service_tickets_ticket_type ON service_tickets (ticket_type);
CREATE INDEX IF NOT EXISTS ix_service_tickets_sync_status ON service_tickets (sync_status);
CREATE INDEX IF NOT EXISTS ix_service_tickets_updated_at ON service_tickets (updated_at);
CREATE INDEX IF NOT EXISTS ix_service_tickets_estimated_due_at ON service_tickets (estimated_due_at);

CREATE TABLE IF NOT EXISTS ticket_status_histories (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    ticket_id UUID NOT NULL REFERENCES service_tickets (id) ON DELETE RESTRICT,
    from_status VARCHAR(20),
    to_status VARCHAR(20) NOT NULL,
    changed_by_id UUID NOT NULL REFERENCES users (id) ON DELETE RESTRICT,
    notes TEXT,
    changed_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    node_origin VARCHAR(10) NOT NULL DEFAULT 'PC',
    sync_status VARCHAR(16) NOT NULL DEFAULT 'PENDING',
    synced_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_ticket_status_histories_valid_to_status CHECK (to_status IN (
        'MASUK', 'DIKERJAKAN', 'DIAGNOSA', 'MENUNGGU_PART',
        'PERBAIKAN', 'RUNNING_TEST', 'SELESAI', 'LUNAS', 'BATAL'
    )),
    CONSTRAINT ck_ticket_status_histories_valid_node_origin CHECK (node_origin IN ('PC', 'GW')),
    CONSTRAINT ck_ticket_status_histories_valid_sync_status CHECK (sync_status IN ('PENDING', 'SYNCED'))
);

CREATE INDEX IF NOT EXISTS ix_ticket_status_histories_ticket_id ON ticket_status_histories (ticket_id);
CREATE INDEX IF NOT EXISTS ix_ticket_status_histories_to_status ON ticket_status_histories (to_status);
CREATE INDEX IF NOT EXISTS ix_ticket_status_histories_changed_at ON ticket_status_histories (changed_at);
CREATE INDEX IF NOT EXISTS ix_ticket_status_histories_sync_status ON ticket_status_histories (sync_status);

CREATE TABLE IF NOT EXISTS purchase_orders (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    po_number VARCHAR(48) NOT NULL UNIQUE,
    supplier_id UUID REFERENCES suppliers (id) ON DELETE RESTRICT,
    ticket_part_request_id UUID, -- FK ditambahkan via ALTER TABLE setelah ticket_part_requests
    approved_by_id UUID REFERENCES users (id) ON DELETE RESTRICT,
    status VARCHAR(24) NOT NULL DEFAULT 'DRAFT',
    notes TEXT,
    node_origin VARCHAR(10) NOT NULL DEFAULT 'PC',
    sync_status VARCHAR(16) NOT NULL DEFAULT 'PENDING',
    synced_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_purchase_orders_valid_po_status CHECK (status IN ('DRAFT', 'APPROVED', 'ORDERED', 'PARTIALLY_RECEIVED', 'RECEIVED', 'CANCELLED')),
    CONSTRAINT ck_purchase_orders_valid_node_origin CHECK (node_origin IN ('PC', 'GW')),
    CONSTRAINT ck_purchase_orders_valid_sync_status CHECK (sync_status IN ('PENDING', 'SYNCED'))
);

CREATE INDEX IF NOT EXISTS ix_purchase_orders_supplier_id ON purchase_orders (supplier_id);
CREATE INDEX IF NOT EXISTS ix_purchase_orders_status ON purchase_orders (status);

CREATE TABLE IF NOT EXISTS purchase_order_items (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    purchase_order_id UUID NOT NULL REFERENCES purchase_orders (id) ON DELETE CASCADE,
    item_id UUID REFERENCES items (id) ON DELETE RESTRICT,
    description VARCHAR(255) NOT NULL,
    quantity INTEGER NOT NULL DEFAULT 1,
    estimated_unit_cost NUMERIC(15, 2) NOT NULL DEFAULT 0.00,
    node_origin VARCHAR(10) NOT NULL DEFAULT 'PC',
    sync_status VARCHAR(16) NOT NULL DEFAULT 'PENDING',
    synced_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_purchase_order_items_positive_quantity CHECK (quantity > 0),
    CONSTRAINT ck_purchase_order_items_non_negative_cost CHECK (estimated_unit_cost >= 0),
    CONSTRAINT ck_purchase_order_items_valid_node_origin CHECK (node_origin IN ('PC', 'GW')),
    CONSTRAINT ck_purchase_order_items_valid_sync_status CHECK (sync_status IN ('PENDING', 'SYNCED'))
);

CREATE INDEX IF NOT EXISTS ix_po_items_po_id ON purchase_order_items (purchase_order_id);

CREATE TABLE IF NOT EXISTS purchase_invoices (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    invoice_number VARCHAR(48) NOT NULL UNIQUE,
    supplier_invoice_ref VARCHAR(64),
    invoice_type VARCHAR(24) NOT NULL,
    supplier_id UUID REFERENCES suppliers (id) ON DELETE RESTRICT,
    purchase_order_id UUID REFERENCES purchase_orders (id) ON DELETE RESTRICT,
    invoice_date DATE NOT NULL,
    payment_method VARCHAR(20) NOT NULL,
    credit_account_id UUID NOT NULL REFERENCES chart_of_accounts (id) ON DELETE RESTRICT,
    subtotal NUMERIC(15, 2) NOT NULL DEFAULT 0.00,
    shipping_cost NUMERIC(15, 2) NOT NULL DEFAULT 0.00,
    total_amount NUMERIC(15, 2) NOT NULL DEFAULT 0.00,
    status VARCHAR(12) NOT NULL DEFAULT 'POSTED',
    notes TEXT,
    void_reason TEXT,
    voided_by_id UUID REFERENCES users (id) ON DELETE RESTRICT,
    voided_at TIMESTAMPTZ,
    journal_entry_id UUID REFERENCES journal_entries (id) ON DELETE RESTRICT,
    void_journal_entry_id UUID REFERENCES journal_entries (id) ON DELETE RESTRICT,
    created_by_id UUID NOT NULL REFERENCES users (id) ON DELETE RESTRICT,
    node_origin VARCHAR(10) NOT NULL DEFAULT 'PC',
    sync_status VARCHAR(16) NOT NULL DEFAULT 'PENDING',
    synced_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_purchase_invoices_valid_invoice_type CHECK (invoice_type IN ('SPAREPART_INVENTORY', 'OPERATIONAL_EXPENSE')),
    CONSTRAINT ck_purchase_invoices_valid_payment_method CHECK (payment_method IN ('CASH', 'BANK_TRANSFER', 'QRIS', 'CREDIT_AP')),
    CONSTRAINT ck_purchase_invoices_valid_document_status CHECK (status IN ('POSTED', 'VOIDED')),
    CONSTRAINT ck_purchase_invoices_non_negative_amounts CHECK (subtotal >= 0 AND shipping_cost >= 0 AND total_amount >= 0),
    CONSTRAINT ck_purchase_invoices_void_requires_reason CHECK (status <> 'VOIDED' OR (void_reason IS NOT NULL AND length(trim(void_reason)) > 0)),
    CONSTRAINT ck_purchase_invoices_valid_node_origin CHECK (node_origin IN ('PC', 'GW')),
    CONSTRAINT ck_purchase_invoices_valid_sync_status CHECK (sync_status IN ('PENDING', 'SYNCED'))
);

CREATE INDEX IF NOT EXISTS ix_purchase_invoices_type ON purchase_invoices (invoice_type);
CREATE INDEX IF NOT EXISTS ix_purchase_invoices_supplier_id ON purchase_invoices (supplier_id);
CREATE INDEX IF NOT EXISTS ix_purchase_invoices_invoice_date ON purchase_invoices (invoice_date);
CREATE INDEX IF NOT EXISTS ix_purchase_invoices_status ON purchase_invoices (status);

CREATE TABLE IF NOT EXISTS purchase_invoice_items (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    purchase_invoice_id UUID NOT NULL REFERENCES purchase_invoices (id) ON DELETE CASCADE,
    item_id UUID NOT NULL REFERENCES items (id) ON DELETE RESTRICT,
    description VARCHAR(255) NOT NULL,
    quantity INTEGER NOT NULL DEFAULT 1,
    unit_price NUMERIC(15, 2) NOT NULL,
    allocated_shipping NUMERIC(15, 2) NOT NULL DEFAULT 0.00,
    effective_unit_hpp NUMERIC(15, 2) NOT NULL DEFAULT 0.00,
    line_total NUMERIC(15, 2) NOT NULL,
    expense_account_id UUID REFERENCES chart_of_accounts (id) ON DELETE RESTRICT,
    node_origin VARCHAR(10) NOT NULL DEFAULT 'PC',
    sync_status VARCHAR(16) NOT NULL DEFAULT 'PENDING',
    synced_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_purchase_invoice_items_positive_quantity CHECK (quantity > 0),
    CONSTRAINT ck_purchase_invoice_items_non_negative_costs CHECK (unit_price >= 0 AND allocated_shipping >= 0 AND effective_unit_hpp >= 0 AND line_total >= 0),
    CONSTRAINT ck_purchase_invoice_items_valid_node_origin CHECK (node_origin IN ('PC', 'GW')),
    CONSTRAINT ck_purchase_invoice_items_valid_sync_status CHECK (sync_status IN ('PENDING', 'SYNCED'))
);

CREATE INDEX IF NOT EXISTS ix_purchase_inv_items_inv_id ON purchase_invoice_items (purchase_invoice_id);

-- ----------------------------------------------------------------------------
-- 7. QR UNIT SPAREPART, REQUEST PART, PEMAKAIAN PART, LEDGER STOK & OPNAME
-- ----------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS sparepart_unit_qrs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    qr_code VARCHAR(80) NOT NULL UNIQUE,
    item_id UUID NOT NULL REFERENCES items (id) ON DELETE RESTRICT,
    purchase_order_id UUID REFERENCES purchase_orders (id) ON DELETE RESTRICT,
    purchase_invoice_item_id UUID REFERENCES purchase_invoice_items (id) ON DELETE RESTRICT,
    unit_hpp NUMERIC(15, 2) NOT NULL DEFAULT 0.00,
    status VARCHAR(24) NOT NULL DEFAULT 'ORDERED',
    current_ticket_id UUID REFERENCES service_tickets (id) ON DELETE RESTRICT,
    node_origin VARCHAR(10) NOT NULL DEFAULT 'PC',
    sync_status VARCHAR(16) NOT NULL DEFAULT 'PENDING',
    synced_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_sparepart_unit_qrs_non_negative_unit_hpp CHECK (unit_hpp >= 0),
    CONSTRAINT ck_sparepart_unit_qrs_valid_qr_status CHECK (status IN ('ORDERED', 'AVAILABLE', 'RESERVED', 'INSTALLED', 'RETURNED_TO_STOCK', 'DEFECTIVE')),
    CONSTRAINT ck_sparepart_unit_qrs_valid_node_origin CHECK (node_origin IN ('PC', 'GW')),
    CONSTRAINT ck_sparepart_unit_qrs_valid_sync_status CHECK (sync_status IN ('PENDING', 'SYNCED'))
);

CREATE INDEX IF NOT EXISTS ix_sparepart_unit_qrs_item_id ON sparepart_unit_qrs (item_id);
CREATE INDEX IF NOT EXISTS ix_sparepart_unit_qrs_status ON sparepart_unit_qrs (status);
CREATE INDEX IF NOT EXISTS ix_sparepart_unit_qrs_ticket_id ON sparepart_unit_qrs (current_ticket_id);

CREATE TABLE IF NOT EXISTS ticket_part_requests (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    ticket_id UUID NOT NULL REFERENCES service_tickets (id) ON DELETE RESTRICT,
    requested_by_id UUID NOT NULL REFERENCES users (id) ON DELETE RESTRICT,
    item_id UUID REFERENCES items (id) ON DELETE RESTRICT,
    category_id UUID NOT NULL REFERENCES master_categories (id) ON DELETE RESTRICT,
    brand_id UUID REFERENCES master_brands (id) ON DELETE RESTRICT,
    series_spec VARCHAR(160) NOT NULL,
    locked_params JSONB NOT NULL DEFAULT '{}'::jsonb,
    standardized_part_name VARCHAR(255) NOT NULL,
    quantity INTEGER NOT NULL DEFAULT 1,
    estimated_sell_price NUMERIC(15, 2) NOT NULL DEFAULT 0.00,
    status VARCHAR(24) NOT NULL DEFAULT 'REQUESTED',
    customer_confirmed_at TIMESTAMPTZ,
    approved_by_id UUID REFERENCES users (id) ON DELETE RESTRICT,
    approved_at TIMESTAMPTZ,
    rejection_reason TEXT,
    purchase_order_id UUID REFERENCES purchase_orders (id) ON DELETE RESTRICT,
    node_origin VARCHAR(10) NOT NULL DEFAULT 'PC',
    sync_status VARCHAR(16) NOT NULL DEFAULT 'PENDING',
    synced_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_ticket_part_requests_positive_quantity CHECK (quantity > 0),
    CONSTRAINT ck_ticket_part_requests_non_negative_estimate CHECK (estimated_sell_price >= 0),
    CONSTRAINT ck_ticket_part_requests_valid_request_status CHECK (status IN (
        'REQUESTED', 'CUSTOMER_CONFIRMED', 'APPROVED_SPV', 'REJECTED',
        'PO_CREATED', 'RECEIVED', 'CANCELLED'
    )),
    CONSTRAINT ck_ticket_part_requests_valid_node_origin CHECK (node_origin IN ('PC', 'GW')),
    CONSTRAINT ck_ticket_part_requests_valid_sync_status CHECK (sync_status IN ('PENDING', 'SYNCED'))
);

CREATE INDEX IF NOT EXISTS ix_ticket_part_requests_ticket_id ON ticket_part_requests (ticket_id);
CREATE INDEX IF NOT EXISTS ix_ticket_part_requests_status ON ticket_part_requests (status);
CREATE INDEX IF NOT EXISTS ix_ticket_part_requests_po_id ON ticket_part_requests (purchase_order_id);

CREATE TABLE IF NOT EXISTS ticket_part_usages (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    ticket_id UUID NOT NULL REFERENCES service_tickets (id) ON DELETE RESTRICT,
    item_id UUID NOT NULL REFERENCES items (id) ON DELETE RESTRICT,
    sparepart_unit_qr_id UUID REFERENCES sparepart_unit_qrs (id) ON DELETE RESTRICT,
    quantity INTEGER NOT NULL DEFAULT 1,
    unit_hpp_snapshot NUMERIC(15, 2) NOT NULL DEFAULT 0.00,
    unit_sell_price NUMERIC(15, 2) NOT NULL DEFAULT 0.00,
    warranty_days INTEGER NOT NULL DEFAULT 30,
    usage_status VARCHAR(16) NOT NULL DEFAULT 'RESERVED',
    reserved_by_id UUID NOT NULL REFERENCES users (id) ON DELETE RESTRICT,
    reserved_at TIMESTAMPTZ NOT NULL,
    unreserved_by_id UUID REFERENCES users (id) ON DELETE RESTRICT,
    unreserved_at TIMESTAMPTZ,
    unreserve_reason TEXT,
    node_origin VARCHAR(10) NOT NULL DEFAULT 'PC',
    sync_status VARCHAR(16) NOT NULL DEFAULT 'PENDING',
    synced_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_ticket_part_usages_positive_quantity CHECK (quantity > 0),
    CONSTRAINT ck_ticket_part_usages_non_negative_prices CHECK (unit_hpp_snapshot >= 0 AND unit_sell_price >= 0),
    CONSTRAINT ck_ticket_part_usages_valid_warranty_days CHECK (warranty_days IN (0, 7, 30, 90)),
    CONSTRAINT ck_ticket_part_usages_valid_usage_status CHECK (usage_status IN ('RESERVED', 'INSTALLED', 'UNRESERVED', 'INVOICED')),
    CONSTRAINT ck_ticket_part_usages_valid_node_origin CHECK (node_origin IN ('PC', 'GW')),
    CONSTRAINT ck_ticket_part_usages_valid_sync_status CHECK (sync_status IN ('PENDING', 'SYNCED'))
);

CREATE INDEX IF NOT EXISTS ix_ticket_part_usages_ticket_id ON ticket_part_usages (ticket_id);
CREATE INDEX IF NOT EXISTS ix_ticket_part_usages_item_id ON ticket_part_usages (item_id);
CREATE INDEX IF NOT EXISTS ix_ticket_part_usages_status ON ticket_part_usages (usage_status);

CREATE TABLE IF NOT EXISTS stock_movements (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    item_id UUID NOT NULL REFERENCES items (id) ON DELETE RESTRICT,
    movement_type VARCHAR(24) NOT NULL,
    qty_delta INTEGER NOT NULL DEFAULT 0,
    reserved_delta INTEGER NOT NULL DEFAULT 0,
    unit_cost_hpp NUMERIC(15, 2) NOT NULL DEFAULT 0.00,
    reference_type VARCHAR(48) NOT NULL,
    reference_id UUID,
    notes TEXT,
    created_by_id UUID NOT NULL REFERENCES users (id) ON DELETE RESTRICT,
    node_origin VARCHAR(10) NOT NULL DEFAULT 'PC',
    sync_status VARCHAR(16) NOT NULL DEFAULT 'PENDING',
    synced_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_stock_movements_valid_movement_type CHECK (movement_type IN (
        'PURCHASE_IN', 'RESERVE_TO_TICKET', 'UNRESERVE_TO_STOCK',
        'SALE_OUT', 'VOID_RESTORE', 'OPNAME_ADJUSTMENT', 'RMA_REPLACEMENT'
    )),
    CONSTRAINT ck_stock_movements_non_zero_movement CHECK (qty_delta <> 0 OR reserved_delta <> 0),
    CONSTRAINT ck_stock_movements_non_negative_unit_cost CHECK (unit_cost_hpp >= 0),
    CONSTRAINT ck_stock_movements_valid_node_origin CHECK (node_origin IN ('PC', 'GW')),
    CONSTRAINT ck_stock_movements_valid_sync_status CHECK (sync_status IN ('PENDING', 'SYNCED'))
);

CREATE INDEX IF NOT EXISTS ix_stock_movements_item_id ON stock_movements (item_id);
CREATE INDEX IF NOT EXISTS ix_stock_movements_type ON stock_movements (movement_type);
CREATE INDEX IF NOT EXISTS ix_stock_movements_ref_id ON stock_movements (reference_id);
CREATE INDEX IF NOT EXISTS ix_stock_movements_created_at ON stock_movements (created_at);
CREATE INDEX IF NOT EXISTS ix_stock_movements_sync_status ON stock_movements (sync_status);

CREATE TABLE IF NOT EXISTS stock_opnames (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    opname_number VARCHAR(48) NOT NULL UNIQUE,
    status VARCHAR(16) NOT NULL DEFAULT 'DRAFT',
    notes TEXT,
    created_by_id UUID NOT NULL REFERENCES users (id) ON DELETE RESTRICT,
    approved_by_id UUID REFERENCES users (id) ON DELETE RESTRICT,
    approved_at TIMESTAMPTZ,
    journal_entry_id UUID REFERENCES journal_entries (id) ON DELETE RESTRICT,
    node_origin VARCHAR(10) NOT NULL DEFAULT 'PC',
    sync_status VARCHAR(16) NOT NULL DEFAULT 'PENDING',
    synced_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_stock_opnames_valid_opname_status CHECK (status IN ('DRAFT', 'SUBMITTED', 'APPROVED', 'REJECTED')),
    CONSTRAINT ck_stock_opnames_valid_node_origin CHECK (node_origin IN ('PC', 'GW')),
    CONSTRAINT ck_stock_opnames_valid_sync_status CHECK (sync_status IN ('PENDING', 'SYNCED'))
);

CREATE TABLE IF NOT EXISTS stock_opname_lines (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    opname_id UUID NOT NULL REFERENCES stock_opnames (id) ON DELETE CASCADE,
    item_id UUID NOT NULL REFERENCES items (id) ON DELETE RESTRICT,
    system_qty INTEGER NOT NULL,
    physical_qty INTEGER NOT NULL,
    variance_qty INTEGER NOT NULL,
    unit_hpp_snapshot NUMERIC(15, 2) NOT NULL DEFAULT 0.00,
    notes TEXT,
    node_origin VARCHAR(10) NOT NULL DEFAULT 'PC',
    sync_status VARCHAR(16) NOT NULL DEFAULT 'PENDING',
    synced_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_opname_item UNIQUE (opname_id, item_id),
    CONSTRAINT ck_stock_opname_lines_non_negative_qty CHECK (system_qty >= 0 AND physical_qty >= 0),
    CONSTRAINT ck_stock_opname_lines_non_negative_unit_hpp CHECK (unit_hpp_snapshot >= 0),
    CONSTRAINT ck_stock_opname_lines_valid_node_origin CHECK (node_origin IN ('PC', 'GW')),
    CONSTRAINT ck_stock_opname_lines_valid_sync_status CHECK (sync_status IN ('PENDING', 'SYNCED'))
);

-- ----------------------------------------------------------------------------
-- 8. NOTA DP, FAKTUR JUAL, SPLIT PAYMENT & JADWAL BEBAN RUTIN
-- ----------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS down_payment_notes (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    dp_number VARCHAR(48) NOT NULL UNIQUE,
    ticket_id UUID NOT NULL REFERENCES service_tickets (id) ON DELETE RESTRICT,
    customer_id UUID NOT NULL REFERENCES customers (id) ON DELETE RESTRICT,
    amount NUMERIC(15, 2) NOT NULL,
    payment_method VARCHAR(20) NOT NULL,
    cash_account_id UUID NOT NULL REFERENCES chart_of_accounts (id) ON DELETE RESTRICT,
    status VARCHAR(24) NOT NULL DEFAULT 'ACTIVE',
    applied_invoice_id UUID, -- FK ditambahkan via ALTER TABLE setelah sales_invoices
    refund_amount NUMERIC(15, 2) NOT NULL DEFAULT 0.00,
    check_fee_amount NUMERIC(15, 2) NOT NULL DEFAULT 0.00,
    settlement_notes TEXT,
    settled_at TIMESTAMPTZ,
    journal_entry_id UUID REFERENCES journal_entries (id) ON DELETE RESTRICT,
    settlement_journal_entry_id UUID REFERENCES journal_entries (id) ON DELETE RESTRICT,
    created_by_id UUID NOT NULL REFERENCES users (id) ON DELETE RESTRICT,
    node_origin VARCHAR(10) NOT NULL DEFAULT 'PC',
    sync_status VARCHAR(16) NOT NULL DEFAULT 'PENDING',
    synced_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_down_payment_notes_positive_dp_amount CHECK (amount > 0),
    CONSTRAINT ck_down_payment_notes_valid_dp_settlement_amounts CHECK (refund_amount >= 0 AND check_fee_amount >= 0 AND (refund_amount + check_fee_amount) <= amount),
    CONSTRAINT ck_down_payment_notes_valid_dp_payment_method CHECK (payment_method IN ('CASH', 'BANK_TRANSFER', 'QRIS')),
    CONSTRAINT ck_down_payment_notes_valid_dp_status CHECK (status IN ('ACTIVE', 'APPLIED', 'REFUNDED_FULL', 'PARTIAL_CHECK_FEE', 'FORFEITED_CHECK_FEE', 'VOIDED')),
    CONSTRAINT ck_down_payment_notes_valid_node_origin CHECK (node_origin IN ('PC', 'GW')),
    CONSTRAINT ck_down_payment_notes_valid_sync_status CHECK (sync_status IN ('PENDING', 'SYNCED'))
);

CREATE INDEX IF NOT EXISTS ix_down_payment_notes_ticket_id ON down_payment_notes (ticket_id);
CREATE INDEX IF NOT EXISTS ix_down_payment_notes_customer_id ON down_payment_notes (customer_id);
CREATE INDEX IF NOT EXISTS ix_down_payment_notes_status ON down_payment_notes (status);

CREATE TABLE IF NOT EXISTS sales_invoices (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    invoice_number VARCHAR(48) NOT NULL UNIQUE,
    ticket_id UUID REFERENCES service_tickets (id) ON DELETE RESTRICT,
    customer_id UUID NOT NULL REFERENCES customers (id) ON DELETE RESTRICT,
    warranty_qr_code VARCHAR(80) NOT NULL UNIQUE,
    service_subtotal NUMERIC(15, 2) NOT NULL DEFAULT 0.00,
    parts_subtotal NUMERIC(15, 2) NOT NULL DEFAULT 0.00,
    discount_amount NUMERIC(15, 2) NOT NULL DEFAULT 0.00,
    grand_total NUMERIC(15, 2) NOT NULL DEFAULT 0.00,
    dp_deducted_amount NUMERIC(15, 2) NOT NULL DEFAULT 0.00,
    net_payable_amount NUMERIC(15, 2) NOT NULL DEFAULT 0.00,
    paid_amount NUMERIC(15, 2) NOT NULL DEFAULT 0.00,
    receivable_amount NUMERIC(15, 2) NOT NULL DEFAULT 0.00,
    total_hpp NUMERIC(15, 2) NOT NULL DEFAULT 0.00,
    interruption_reason_snapshot TEXT,
    status VARCHAR(12) NOT NULL DEFAULT 'PAID',
    void_reason TEXT,
    voided_by_id UUID REFERENCES users (id) ON DELETE RESTRICT,
    voided_at TIMESTAMPTZ,
    journal_entry_id UUID REFERENCES journal_entries (id) ON DELETE RESTRICT,
    void_journal_entry_id UUID REFERENCES journal_entries (id) ON DELETE RESTRICT,
    created_by_id UUID NOT NULL REFERENCES users (id) ON DELETE RESTRICT,
    node_origin VARCHAR(10) NOT NULL DEFAULT 'PC',
    sync_status VARCHAR(16) NOT NULL DEFAULT 'PENDING',
    synced_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_sales_invoices_valid_sales_invoice_status CHECK (status IN ('UNPAID', 'PARTIAL', 'PAID', 'VOIDED')),
    CONSTRAINT ck_sales_invoices_non_negative_amounts CHECK (
        service_subtotal >= 0 AND parts_subtotal >= 0 AND discount_amount >= 0
        AND grand_total >= 0 AND dp_deducted_amount >= 0 AND net_payable_amount >= 0
        AND paid_amount >= 0 AND receivable_amount >= 0 AND total_hpp >= 0
    ),
    CONSTRAINT ck_sales_invoices_void_requires_reason CHECK (status <> 'VOIDED' OR (void_reason IS NOT NULL AND length(trim(void_reason)) > 0)),
    CONSTRAINT ck_sales_invoices_valid_node_origin CHECK (node_origin IN ('PC', 'GW')),
    CONSTRAINT ck_sales_invoices_valid_sync_status CHECK (sync_status IN ('PENDING', 'SYNCED'))
);

CREATE INDEX IF NOT EXISTS ix_sales_invoices_ticket_id ON sales_invoices (ticket_id);
CREATE INDEX IF NOT EXISTS ix_sales_invoices_customer_id ON sales_invoices (customer_id);
CREATE INDEX IF NOT EXISTS ix_sales_invoices_status ON sales_invoices (status);
CREATE INDEX IF NOT EXISTS ix_sales_invoices_sync_status ON sales_invoices (sync_status);

CREATE TABLE IF NOT EXISTS sales_invoice_items (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    sales_invoice_id UUID NOT NULL REFERENCES sales_invoices (id) ON DELETE CASCADE,
    item_type VARCHAR(16) NOT NULL,
    item_id UUID REFERENCES items (id) ON DELETE RESTRICT,
    ticket_part_usage_id UUID REFERENCES ticket_part_usages (id) ON DELETE RESTRICT,
    description VARCHAR(255) NOT NULL,
    quantity INTEGER NOT NULL DEFAULT 1,
    unit_price NUMERIC(15, 2) NOT NULL,
    unit_hpp NUMERIC(15, 2) NOT NULL DEFAULT 0.00,
    line_total NUMERIC(15, 2) NOT NULL,
    warranty_days INTEGER NOT NULL DEFAULT 0,
    warranty_expires_at DATE,
    node_origin VARCHAR(10) NOT NULL DEFAULT 'PC',
    sync_status VARCHAR(16) NOT NULL DEFAULT 'PENDING',
    synced_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_sales_invoice_items_valid_sales_item_type CHECK (item_type IN ('SERVICE_FEE', 'SPAREPART', 'CHECK_FEE')),
    CONSTRAINT ck_sales_invoice_items_positive_quantity CHECK (quantity > 0),
    CONSTRAINT ck_sales_invoice_items_non_negative_prices CHECK (unit_price >= 0 AND unit_hpp >= 0 AND line_total >= 0),
    CONSTRAINT ck_sales_invoice_items_valid_warranty_days CHECK (warranty_days IN (0, 7, 30, 90)),
    CONSTRAINT ck_sales_invoice_items_valid_node_origin CHECK (node_origin IN ('PC', 'GW')),
    CONSTRAINT ck_sales_invoice_items_valid_sync_status CHECK (sync_status IN ('PENDING', 'SYNCED'))
);

CREATE INDEX IF NOT EXISTS ix_sales_invoice_items_inv_id ON sales_invoice_items (sales_invoice_id);

CREATE TABLE IF NOT EXISTS payment_splits (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    sales_invoice_id UUID NOT NULL REFERENCES sales_invoices (id) ON DELETE CASCADE,
    payment_method VARCHAR(20) NOT NULL,
    account_id UUID NOT NULL REFERENCES chart_of_accounts (id) ON DELETE RESTRICT,
    amount NUMERIC(15, 2) NOT NULL,
    reference_number VARCHAR(80),
    paid_at TIMESTAMPTZ NOT NULL,
    received_by_id UUID NOT NULL REFERENCES users (id) ON DELETE RESTRICT,
    node_origin VARCHAR(10) NOT NULL DEFAULT 'PC',
    sync_status VARCHAR(16) NOT NULL DEFAULT 'PENDING',
    synced_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_payment_splits_valid_split_method CHECK (payment_method IN ('CASH', 'BANK_TRANSFER', 'QRIS', 'RECEIVABLE_AR')),
    CONSTRAINT ck_payment_splits_positive_split_amount CHECK (amount > 0),
    CONSTRAINT ck_payment_splits_valid_node_origin CHECK (node_origin IN ('PC', 'GW')),
    CONSTRAINT ck_payment_splits_valid_sync_status CHECK (sync_status IN ('PENDING', 'SYNCED'))
);

CREATE INDEX IF NOT EXISTS ix_payment_splits_inv_id ON payment_splits (sales_invoice_id);

CREATE TABLE IF NOT EXISTS recurring_expense_schedules (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name VARCHAR(120) NOT NULL UNIQUE,
    due_day_of_month INTEGER NOT NULL,
    reminder_days_before INTEGER NOT NULL DEFAULT 3,
    estimated_amount NUMERIC(15, 2) NOT NULL DEFAULT 0.00,
    item_id UUID NOT NULL REFERENCES items (id) ON DELETE RESTRICT,
    expense_account_id UUID NOT NULL REFERENCES chart_of_accounts (id) ON DELETE RESTRICT,
    last_reminded_at TIMESTAMPTZ,
    last_paid_period VARCHAR(7),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    node_origin VARCHAR(10) NOT NULL DEFAULT 'PC',
    sync_status VARCHAR(16) NOT NULL DEFAULT 'PENDING',
    synced_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_recurring_expense_schedules_valid_due_day CHECK (due_day_of_month >= 1 AND due_day_of_month <= 28),
    CONSTRAINT ck_recurring_expense_schedules_valid_reminder_days CHECK (reminder_days_before >= 0 AND reminder_days_before <= 14),
    CONSTRAINT ck_recurring_expense_schedules_non_negative_estimate CHECK (estimated_amount >= 0),
    CONSTRAINT ck_recurring_expense_schedules_valid_node_origin CHECK (node_origin IN ('PC', 'GW')),
    CONSTRAINT ck_recurring_expense_schedules_valid_sync_status CHECK (sync_status IN ('PENDING', 'SYNCED'))
);

-- ----------------------------------------------------------------------------
-- 9. SINKRONISASI WATERMARK & CACHE DUAL-AI
-- ----------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS sync_watermarks (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    peer_node VARCHAR(10) NOT NULL UNIQUE,
    last_synced_timestamp TIMESTAMPTZ,
    last_push_at TIMESTAMPTZ,
    last_pull_at TIMESTAMPTZ,
    last_status VARCHAR(16) NOT NULL DEFAULT 'IDLE',
    last_error TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_sync_watermarks_valid_peer_node CHECK (peer_node IN ('PC', 'GW')),
    CONSTRAINT ck_sync_watermarks_valid_sync_watermark_status CHECK (last_status IN ('IDLE', 'OK', 'ERROR'))
);

CREATE TABLE IF NOT EXISTS ai_response_caches (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    prompt_hash VARCHAR(64) NOT NULL UNIQUE,
    ai_provider VARCHAR(16) NOT NULL,
    task_type VARCHAR(48) NOT NULL,
    sanitized_prompt TEXT NOT NULL,
    response_text TEXT NOT NULL,
    hit_count INTEGER NOT NULL DEFAULT 0,
    expires_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_ai_response_caches_valid_ai_provider CHECK (ai_provider IN ('OLLAMA', 'GEMINI')),
    CONSTRAINT ck_ai_response_caches_non_negative_hit_count CHECK (hit_count >= 0)
);

CREATE INDEX IF NOT EXISTS ix_ai_response_caches_provider ON ai_response_caches (ai_provider);
CREATE INDEX IF NOT EXISTS ix_ai_response_caches_task_type ON ai_response_caches (task_type);
CREATE INDEX IF NOT EXISTS ix_ai_response_caches_expires_at ON ai_response_caches (expires_at);

-- ----------------------------------------------------------------------------
-- 10. FOREIGN KEY SIKLIK (ditambahkan setelah seluruh tabel terbentuk)
-- ----------------------------------------------------------------------------

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'fk_service_tickets_parent_sales_invoice') THEN
        ALTER TABLE service_tickets
            ADD CONSTRAINT fk_service_tickets_parent_sales_invoice
            FOREIGN KEY (parent_sales_invoice_id) REFERENCES sales_invoices (id) ON DELETE RESTRICT;
    END IF;

    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'fk_purchase_orders_part_request') THEN
        ALTER TABLE purchase_orders
            ADD CONSTRAINT fk_purchase_orders_part_request
            FOREIGN KEY (ticket_part_request_id) REFERENCES ticket_part_requests (id) ON DELETE RESTRICT;
    END IF;

    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'fk_dp_notes_applied_invoice') THEN
        ALTER TABLE down_payment_notes
            ADD CONSTRAINT fk_dp_notes_applied_invoice
            FOREIGN KEY (applied_invoice_id) REFERENCES sales_invoices (id) ON DELETE RESTRICT;
    END IF;

    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'fk_customers_linked_supplier') THEN
        ALTER TABLE customers
            ADD CONSTRAINT fk_customers_linked_supplier
            FOREIGN KEY (linked_supplier_id) REFERENCES suppliers (id) ON DELETE SET NULL;
    END IF;
END;
$$;

-- ----------------------------------------------------------------------------
-- 11. PEMASANGAN TRIGGERS (IMMUTABILITY, STOCK LEDGER, DOUBLE-ENTRY, UPDATED_AT)
-- ----------------------------------------------------------------------------

DROP TRIGGER IF EXISTS trg_audit_logs_immutable ON audit_logs;
CREATE TRIGGER trg_audit_logs_immutable
    BEFORE UPDATE OR DELETE ON audit_logs
    FOR EACH ROW EXECUTE FUNCTION fn_prevent_audit_log_mutation();

DROP TRIGGER IF EXISTS trg_stock_movements_immutable ON stock_movements;
CREATE TRIGGER trg_stock_movements_immutable
    BEFORE UPDATE OR DELETE ON stock_movements
    FOR EACH ROW EXECUTE FUNCTION fn_prevent_stock_movement_mutation();

DROP TRIGGER IF EXISTS trg_stock_movements_apply_item ON stock_movements;
CREATE TRIGGER trg_stock_movements_apply_item
    AFTER INSERT ON stock_movements
    FOR EACH ROW EXECUTE FUNCTION fn_apply_stock_movement_to_item();

DROP TRIGGER IF EXISTS trg_journal_entries_immutable ON journal_entries;
CREATE TRIGGER trg_journal_entries_immutable
    BEFORE UPDATE OR DELETE ON journal_entries
    FOR EACH ROW EXECUTE FUNCTION fn_prevent_posted_journal_entry_mutation();

DROP TRIGGER IF EXISTS trg_journal_lines_immutable ON journal_lines;
CREATE TRIGGER trg_journal_lines_immutable
    BEFORE UPDATE OR DELETE ON journal_lines
    FOR EACH ROW EXECUTE FUNCTION fn_prevent_posted_journal_line_mutation();

DROP TRIGGER IF EXISTS trg_check_journal_balance_lines ON journal_lines;
CREATE CONSTRAINT TRIGGER trg_check_journal_balance_lines
    AFTER INSERT OR UPDATE OR DELETE ON journal_lines
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW EXECUTE FUNCTION fn_check_journal_balance();

DROP TRIGGER IF EXISTS trg_check_journal_balance_entries ON journal_entries;
CREATE CONSTRAINT TRIGGER trg_check_journal_balance_entries
    AFTER INSERT OR UPDATE ON journal_entries
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW EXECUTE FUNCTION fn_check_journal_balance();

DO $$
DECLARE
    v_tbl TEXT;
    v_tables TEXT[] := ARRAY[
        'users', 'master_brands', 'master_device_types', 'master_categories', 'category_parameter_definitions',
        'customers', 'suppliers', 'chart_of_accounts', 'journal_entries', 'journal_lines',
        'daily_closing_logs', 'items', 'customer_devices', 'service_tickets', 'purchase_orders',
        'purchase_order_items', 'purchase_invoices', 'purchase_invoice_items',
        'sparepart_unit_qrs', 'ticket_part_requests', 'ticket_part_usages',
        'stock_opnames', 'stock_opname_lines', 'down_payment_notes', 'sales_invoices',
        'sales_invoice_items', 'payment_splits', 'recurring_expense_schedules',
        'sync_watermarks', 'ai_response_caches'
    ];
BEGIN
    FOREACH v_tbl IN ARRAY v_tables LOOP
        EXECUTE format('DROP TRIGGER IF EXISTS trg_%I_updated_at ON %I;', v_tbl, v_tbl);
        EXECUTE format(
            'CREATE TRIGGER trg_%I_updated_at BEFORE UPDATE ON %I FOR EACH ROW EXECUTE FUNCTION fn_set_updated_at();',
            v_tbl, v_tbl
        );
    END LOOP;
END;
$$;

-- ----------------------------------------------------------------------------
-- 12. PRE-LOADED DATA: 23 AKUN BAKU COA, CONSUMABLES & RUTIN BULANAN
-- ----------------------------------------------------------------------------

INSERT INTO chart_of_accounts (code, name, account_type, normal_balance, is_system_account, is_cash_or_bank, node_origin, sync_status)
VALUES
    ('1-101', 'Kas Tunai (Laci Kasir)', 'ASSET', 'DEBIT', TRUE, TRUE, 'PC', 'SYNCED'),
    ('1-102', 'Rekening Bank Utama (Transfer)', 'ASSET', 'DEBIT', TRUE, TRUE, 'PC', 'SYNCED'),
    ('1-103', 'QRIS Bank', 'ASSET', 'DEBIT', TRUE, TRUE, 'PC', 'SYNCED'),
    ('1-104', 'QRIS DANA', 'ASSET', 'DEBIT', TRUE, TRUE, 'PC', 'SYNCED'),
    ('1-105', 'E-Wallet / Dompet Digital', 'ASSET', 'DEBIT', TRUE, TRUE, 'PC', 'SYNCED'),
    ('1-201', 'Piutang Usaha Pelanggan', 'ASSET', 'DEBIT', TRUE, FALSE, 'PC', 'SYNCED'),
    ('1-301', 'Persediaan Sparepart & Unit Jual', 'ASSET', 'DEBIT', TRUE, FALSE, 'PC', 'SYNCED'),
    ('2-101', 'Hutang Usaha Supplier', 'LIABILITY', 'CREDIT', TRUE, FALSE, 'PC', 'SYNCED'),
    ('2-201', 'Uang Muka Pelanggan (DP Servis)', 'LIABILITY', 'CREDIT', TRUE, FALSE, 'PC', 'SYNCED'),
    ('3-101', 'Modal Pemilik', 'EQUITY', 'CREDIT', TRUE, FALSE, 'PC', 'SYNCED'),
    ('3-201', 'Laba Ditahan', 'EQUITY', 'CREDIT', TRUE, FALSE, 'PC', 'SYNCED'),
    ('4-101', 'Pendapatan Jasa Servis', 'REVENUE', 'CREDIT', TRUE, FALSE, 'PC', 'SYNCED'),
    ('4-102', 'Pendapatan Penjualan Sparepart', 'REVENUE', 'CREDIT', TRUE, FALSE, 'PC', 'SYNCED'),
    ('4-103', 'Pendapatan Jasa Cek / Diagnosa', 'REVENUE', 'CREDIT', TRUE, FALSE, 'PC', 'SYNCED'),
    ('5-101', 'Harga Pokok Penjualan (HPP) Sparepart', 'COGS', 'DEBIT', TRUE, FALSE, 'PC', 'SYNCED'),
    ('6-101', 'Beban Consumables Bengkel', 'EXPENSE', 'DEBIT', TRUE, FALSE, 'PC', 'SYNCED'),
    ('6-102', 'Beban Internet / WiFi', 'EXPENSE', 'DEBIT', TRUE, FALSE, 'PC', 'SYNCED'),
    ('6-103', 'Beban Listrik PLN', 'EXPENSE', 'DEBIT', TRUE, FALSE, 'PC', 'SYNCED'),
    ('6-104', 'Beban Air PDAM', 'EXPENSE', 'DEBIT', TRUE, FALSE, 'PC', 'SYNCED'),
    ('6-105', 'Beban Sewa Tempat', 'EXPENSE', 'DEBIT', TRUE, FALSE, 'PC', 'SYNCED'),
    ('6-201', 'Beban Gaji Karyawan', 'EXPENSE', 'DEBIT', TRUE, FALSE, 'PC', 'SYNCED'),
    ('6-202', 'Beban Honor Magang & Junior', 'EXPENSE', 'DEBIT', TRUE, FALSE, 'PC', 'SYNCED'),
    ('6-203', 'Beban Uang Makan & Transport', 'EXPENSE', 'DEBIT', TRUE, FALSE, 'PC', 'SYNCED')
ON CONFLICT (code) DO NOTHING;

INSERT INTO master_categories (name, entity_type, operational_subtype, is_sparepart, node_origin, sync_status)
VALUES
    ('Consumables Bengkel', 'BARANG_OPERASIONAL', 'CONSUMABLE', FALSE, 'PC', 'SYNCED'),
    ('Utilitas & Rutin Bulanan', 'BARANG_OPERASIONAL', 'RUTIN_BULANAN', FALSE, 'PC', 'SYNCED')
ON CONFLICT (name) DO NOTHING;

-- Pre-loaded Consumables Bengkel (Blueprint Sec 2)
INSERT INTO items (sku, entity_type, operational_subtype, category_id, series_spec, locked_params, standardized_name, unit, hpp_average, default_sell_price, default_warranty_days, stock_on_hand, stock_reserved, default_expense_account_id, node_origin, sync_status)
SELECT
    v.sku, 'BARANG_OPERASIONAL', 'CONSUMABLE', c.id, v.spec, '{}'::jsonb, v.std_name, v.unit, 0.00, 0.00, 0, 0, 0, a.id, 'PC', 'SYNCED'
FROM (VALUES
    ('OP-CON-001', 'Timah Solder 0.8mm', 'Timah Solder 0.8mm', 'roll'),
    ('OP-CON-002', 'Fluks Pasta BGA', 'Fluks Pasta BGA', 'tube'),
    ('OP-CON-003', 'Cairan Pembersih PCB', 'Cairan Pembersih PCB', 'botol'),
    ('OP-CON-004', 'Lakban Kapton', 'Lakban Kapton', 'roll'),
    ('OP-CON-005', 'Thermal Paste', 'Thermal Paste', 'syringe')
) AS v(sku, spec, std_name, unit)
CROSS JOIN master_categories c
CROSS JOIN chart_of_accounts a
WHERE c.name = 'Consumables Bengkel' AND a.code = '6-101'
ON CONFLICT (sku) DO NOTHING;

-- Pre-loaded Operasional Rutin Bulanan (pengingat H-3)
INSERT INTO items (sku, entity_type, operational_subtype, category_id, series_spec, locked_params, standardized_name, unit, hpp_average, default_sell_price, default_warranty_days, stock_on_hand, stock_reserved, default_expense_account_id, node_origin, sync_status)
SELECT
    v.sku, 'BARANG_OPERASIONAL', 'RUTIN_BULANAN', c.id, v.spec, '{}'::jsonb, v.std_name, 'bulan', 0.00, 0.00, 0, 0, 0, a.id, 'PC', 'SYNCED'
FROM (VALUES
    ('OP-RTN-001', 'WiFi Internet', 'Tagihan WiFi Internet', '6-102'),
    ('OP-RTN-002', 'Listrik PLN', 'Tagihan Listrik PLN', '6-103'),
    ('OP-RTN-003', 'Air PDAM', 'Tagihan Air PDAM', '6-104'),
    ('OP-RTN-004', 'Sewa Tempat', 'Sewa Tempat Workshop', '6-105')
) AS v(sku, spec, std_name, acct_code)
CROSS JOIN master_categories c
JOIN chart_of_accounts a ON a.code = v.acct_code
WHERE c.name = 'Utilitas & Rutin Bulanan'
ON CONFLICT (sku) DO NOTHING;
