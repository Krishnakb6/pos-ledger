CREATE TABLE IF NOT EXISTS store_day_totals (
    store_id INTEGER NOT NULL REFERENCES stores(store_id),
    business_date DATE NOT NULL,
    total_sales_minor BIGINT NOT NULL DEFAULT 0,
    total_returns_minor BIGINT NOT NULL DEFAULT 0,
    total_voids_minor BIGINT NOT NULL DEFAULT 0,
    net_sales_minor BIGINT NOT NULL DEFAULT 0,
    entry_count BIGINT NOT NULL DEFAULT 0,
    rebuilt_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (store_id, business_date),
    CHECK (total_sales_minor >= 0),
    CHECK (total_returns_minor >= 0),
    CHECK (total_voids_minor >= 0)
);

CREATE INDEX IF NOT EXISTS idx_store_day_totals_business_date
ON store_day_totals(business_date);


CREATE TABLE IF NOT EXISTS financial_snapshots (
    snapshot_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    event_count BIGINT NOT NULL,
    entry_count BIGINT NOT NULL,
    snapshot_hash VARCHAR(64) NOT NULL,
    max_event_log_id BIGINT NOT NULL DEFAULT 0,
    checkpoint_created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS financial_snapshot_entries (
    snapshot_id BIGINT NOT NULL
        REFERENCES financial_snapshots(snapshot_id) ON DELETE CASCADE,
    event_log_id BIGINT NOT NULL,
    store_id INTEGER NOT NULL,
    business_date DATE NOT NULL,
    original_business_date DATE NOT NULL,
    is_adjustment BOOLEAN NOT NULL,
    entry_type VARCHAR(20) NOT NULL,
    amount_minor BIGINT NOT NULL,
    reference_event_log_id BIGINT,
    PRIMARY KEY (snapshot_id, event_log_id)
);

CREATE INDEX IF NOT EXISTS idx_snapshot_entries_snapshot
ON financial_snapshot_entries(snapshot_id);

CREATE INDEX IF NOT EXISTS idx_event_processing_applied_at
ON event_processing(applied_at)
WHERE processing_status = 'APPLIED';
