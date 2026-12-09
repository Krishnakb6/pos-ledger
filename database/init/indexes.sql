CREATE INDEX IF NOT EXISTS idx_event_log_occurred
ON event_log(occurred_at);

CREATE INDEX IF NOT EXISTS idx_event_log_reference
ON event_log(
    reference_store_id,
    reference_terminal_id,
    reference_event_id
);