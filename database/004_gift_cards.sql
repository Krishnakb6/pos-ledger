
ALTER TABLE event_log
ADD COLUMN is_offline BOOLEAN NOT NULL DEFAULT FALSE;


CREATE TABLE gift_cards (
    gift_card_id VARCHAR(100) PRIMARY KEY,
    balance_minor BIGINT NOT NULL,
    offline_hard_limit_minor BIGINT NOT NULL DEFAULT 0,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CHECK (offline_hard_limit_minor >= 0)
);


CREATE TABLE gift_card_store_limits (
    gift_card_id VARCHAR(100) NOT NULL
        REFERENCES gift_cards(gift_card_id),

    store_id INTEGER NOT NULL
        REFERENCES stores(store_id),

    allocated_limit_minor BIGINT NOT NULL,
    redeemed_minor BIGINT NOT NULL DEFAULT 0,

    PRIMARY KEY (gift_card_id, store_id),

    CHECK (allocated_limit_minor >= 0),
    CHECK (redeemed_minor >= 0),
    CHECK (redeemed_minor <= allocated_limit_minor)
);


CREATE TABLE gift_card_transactions (
    transaction_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    event_log_id BIGINT NOT NULL UNIQUE
        REFERENCES event_log(event_log_id),

    gift_card_id VARCHAR(100) NOT NULL
        REFERENCES gift_cards(gift_card_id),

    store_id INTEGER NOT NULL
        REFERENCES stores(store_id),

    amount_minor BIGINT NOT NULL CHECK (amount_minor > 0),

    redemption_mode VARCHAR(10) NOT NULL
        CHECK (redemption_mode IN ('ONLINE', 'OFFLINE')),

    balance_after_minor BIGINT NOT NULL,

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);


CREATE INDEX idx_gift_card_transactions_card
ON gift_card_transactions(gift_card_id);
