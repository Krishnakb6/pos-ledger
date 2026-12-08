
CREATE INDEX idx_event_log_store
ON event_log(store_id);

CREATE INDEX idx_event_log_occurred
ON event_log(occurred_at);

CREATE INDEX idx_event_log_reference
ON event_log(
    reference_store_id,
    reference_terminal_id,
    reference_event_id
);

CREATE INDEX idx_processing_status
ON event_processing(processing_status);
