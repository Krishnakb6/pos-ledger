
CREATE TABLE stores (
    store_id INTEGER PRIMARY KEY,
    store_name VARCHAR(100) NOT NULL,
    timezone VARCHAR(50) NOT NULL DEFAULT 'Asia/Kolkata'
);

CREATE TABLE event_log (
    event_log_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    event_id VARCHAR(100) NOT NULL,
    store_id INTEGER NOT NULL REFERENCES stores(store_id),
    terminal_id VARCHAR(100) NOT NULL,

    event_type VARCHAR(30) NOT NULL CHECK (
        event_type IN (
            'SALE',
            'RETURN',
            'VOID',
            'GIFTCARD_REDEEM',
            'LOYALTY_EARN',
            'LOYALTY_BURN'
        )
    ),

    amount_minor BIGINT NOT NULL DEFAULT 0,
    points BIGINT NOT NULL DEFAULT 0,

    currency CHAR(3) NOT NULL DEFAULT 'INR',
    occurred_at TIMESTAMPTZ NOT NULL,
    received_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    reference_store_id INTEGER,
    reference_terminal_id VARCHAR(100),
    reference_event_id VARCHAR(100),

    gift_card_id VARCHAR(100),
    customer_id VARCHAR(100),

    payload JSONB NOT NULL DEFAULT '{}'::JSONB,

    CONSTRAINT unique_source_event
        UNIQUE (store_id, terminal_id, event_id),

    CHECK (amount_minor >= 0),
    CHECK (points >= 0),

    CHECK (
        (
            event_type IN (
                'SALE',
                'RETURN',
                'VOID',
                'GIFTCARD_REDEEM'
            )
            AND amount_minor > 0
            AND points = 0
        )
        OR
        (
            event_type IN (
                'LOYALTY_EARN',
                'LOYALTY_BURN'
            )
            AND points > 0
            AND amount_minor = 0
        )
    ),

    CHECK (
        (
            event_type IN ('RETURN', 'VOID')
            AND reference_store_id IS NOT NULL
            AND reference_terminal_id IS NOT NULL
            AND reference_event_id IS NOT NULL
        )
        OR
        (
            event_type NOT IN ('RETURN', 'VOID')
            AND reference_store_id IS NULL
            AND reference_terminal_id IS NULL
            AND reference_event_id IS NULL
        )
    ),

    CHECK (
        event_type <> 'GIFTCARD_REDEEM'
        OR gift_card_id IS NOT NULL
    ),

    CHECK (
        event_type NOT IN ('LOYALTY_EARN', 'LOYALTY_BURN')
        OR customer_id IS NOT NULL
    )
);

CREATE TABLE event_processing (
    event_log_id BIGINT PRIMARY KEY
        REFERENCES event_log(event_log_id),

    processing_status VARCHAR(20) NOT NULL DEFAULT 'PENDING'
        CHECK (
            processing_status IN (
                'PENDING',
                'PARKED',
                'APPLIED',
                'REJECTED'
            )
        ),

    business_date DATE,
    applied_at TIMESTAMPTZ,
    error_message TEXT
);

CREATE TABLE store_day_closures (
    store_id INTEGER NOT NULL REFERENCES stores(store_id),
    business_date DATE NOT NULL,
    closed_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    PRIMARY KEY (store_id, business_date)
);
