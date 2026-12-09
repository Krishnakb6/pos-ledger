
CREATE TABLE loyalty_accounts (
    customer_id VARCHAR(100) PRIMARY KEY,
    total_earned BIGINT NOT NULL DEFAULT 0,
    total_burned BIGINT NOT NULL DEFAULT 0,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CHECK (total_earned >= 0),
    CHECK (total_burned >= 0)
);


CREATE TABLE loyalty_transactions (
    transaction_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    event_log_id BIGINT NOT NULL UNIQUE
        REFERENCES event_log(event_log_id),

    customer_id VARCHAR(100) NOT NULL
        REFERENCES loyalty_accounts(customer_id),

    store_id INTEGER NOT NULL
        REFERENCES stores(store_id),

    event_type VARCHAR(20) NOT NULL
        CHECK (event_type IN ('LOYALTY_EARN', 'LOYALTY_BURN')),

    points BIGINT NOT NULL CHECK (points > 0),

    balance_after BIGINT NOT NULL,

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);


CREATE INDEX idx_loyalty_transactions_customer
ON loyalty_transactions(customer_id);
