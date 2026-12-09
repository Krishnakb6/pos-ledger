CREATE TABLE financial_entries (
    entry_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    event_log_id BIGINT NOT NULL UNIQUE REFERENCES event_log(event_log_id),
    store_id INTEGER NOT NULL REFERENCES stores(store_id),
    business_date DATE NOT NULL,
    entry_type VARCHAR(20) NOT NULL CHECK (
        entry_type IN ('SALE', 'RETURN', 'VOID')
    ),
    amount_minor BIGINT NOT NULL CHECK (amount_minor <> 0),
    reference_event_log_id BIGINT REFERENCES event_log(event_log_id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_financial_entries_store_date
ON financial_entries (store_id, business_date);

CREATE INDEX idx_event_processing_status
ON event_processing (processing_status);