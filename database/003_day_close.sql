ALTER TABLE financial_entries
ADD COLUMN original_business_date DATE,
ADD COLUMN is_adjustment BOOLEAN NOT NULL DEFAULT FALSE;

CREATE INDEX idx_financial_entries_original_date
ON financial_entries (store_id, original_business_date);

CREATE INDEX idx_store_day_closures_closed_at
ON store_day_closures (closed_at);