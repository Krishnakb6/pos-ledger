from app.db import get_db_connection


def get_business_date(cursor, event_log_id):
    cursor.execute(
        """
        SELECT (
            (e.occurred_at AT TIME ZONE s.timezone)
            - INTERVAL '2 hours'
        )::date
        FROM event_log e
        JOIN stores s ON s.store_id = e.store_id
        WHERE e.event_log_id = %s
        """,
        (event_log_id,)
    )

    result = cursor.fetchone()

    if result is None:
        raise ValueError("Event or store not found")

    return result[0]


def get_booking_date(cursor, store_id, original_business_date):
    cursor.execute(
        """
        SELECT EXISTS (
            SELECT 1
            FROM store_day_closures
            WHERE store_id = %s
              AND business_date = %s
        )
        """,
        (store_id, original_business_date)
    )

    is_closed = cursor.fetchone()[0]

    if not is_closed:
        return original_business_date, False

    cursor.execute(
        """
        SELECT day::date
        FROM generate_series(
            %s::date + 1,
            %s::date + 3650,
            INTERVAL '1 day'
        ) AS day
        WHERE NOT EXISTS (
            SELECT 1
            FROM store_day_closures c
            WHERE c.store_id = %s
              AND c.business_date = day::date
        )
        ORDER BY day
        LIMIT 1
        """,
        (original_business_date, original_business_date, store_id)
    )

    result = cursor.fetchone()

    if result is None:
        raise ValueError("Could not find an open business date")

    return result[0], True


def update_processing_status(
    cursor,
    event_log_id,
    status,
    business_date,
    error=None
):
    cursor.execute(
        """
        UPDATE event_processing
        SET processing_status = %s,
            business_date = %s,
            applied_at = CASE
                WHEN %s = 'APPLIED' THEN NOW()
                ELSE NULL
            END,
            error_message = %s
        WHERE event_log_id = %s
        """,
        (status, business_date, status, error, event_log_id)
    )


def process_gift_card_redemption(
    cursor,
    event_log_id,
    store_id,
    gift_card_id,
    amount_minor,
    is_offline,
    booking_date
):
    cursor.execute(
        """
        SELECT
            balance_minor,
            offline_hard_limit_minor,
            is_active
        FROM gift_cards
        WHERE gift_card_id = %s
        FOR UPDATE
        """,
        (gift_card_id,)
    )

    card = cursor.fetchone()

    if card is None or not card[2]:
        update_processing_status(
            cursor,
            event_log_id,
            "REJECTED",
            booking_date,
            "Gift card does not exist or is inactive"
        )
        return "REJECTED"

    balance, hard_limit, is_active = card

    cursor.execute(
        """
        SELECT
            allocated_limit_minor,
            redeemed_minor
        FROM gift_card_store_limits
        WHERE gift_card_id = %s
          AND store_id = %s
        FOR UPDATE
        """,
        (gift_card_id, store_id)
    )

    allocation = cursor.fetchone()

    cursor.execute(
        """
        SELECT COALESCE(
            SUM(allocated_limit_minor - redeemed_minor), 0
        )
        FROM gift_card_store_limits
        WHERE gift_card_id = %s
        """,
        (gift_card_id,)
    )

    remaining_allocations = cursor.fetchone()[0]

    if remaining_allocations > balance + hard_limit:
        update_processing_status(
            cursor,
            event_log_id,
            "REJECTED",
            booking_date,
            "Offline allocations exceed the configured hard limit"
        )
        return "REJECTED"

    if is_offline:
        if allocation is None:
            update_processing_status(
                cursor,
                event_log_id,
                "REJECTED",
                booking_date,
                "No offline allocation exists for this store"
            )
            return "REJECTED"

        allocated_limit, redeemed = allocation

        if redeemed + amount_minor > allocated_limit:
            update_processing_status(
                cursor,
                event_log_id,
                "REJECTED",
                booking_date,
                "Offline store allocation exceeded"
            )
            return "REJECTED"

        redemption_mode = "OFFLINE"

    else:
        available_balance = max(0, balance - remaining_allocations)

        if amount_minor > available_balance:
            update_processing_status(
                cursor,
                event_log_id,
                "REJECTED",
                booking_date,
                "Insufficient available gift card balance"
            )
            return "REJECTED"

        redemption_mode = "ONLINE"

    new_balance = balance - amount_minor

    cursor.execute(
        """
        UPDATE gift_cards
        SET balance_minor = %s
        WHERE gift_card_id = %s
        """,
        (new_balance, gift_card_id)
    )

    if is_offline:
        cursor.execute(
            """
            UPDATE gift_card_store_limits
            SET redeemed_minor = redeemed_minor + %s
            WHERE gift_card_id = %s
              AND store_id = %s
            """,
            (amount_minor, gift_card_id, store_id)
        )

    cursor.execute(
        """
        INSERT INTO gift_card_transactions (
            event_log_id,
            gift_card_id,
            store_id,
            amount_minor,
            redemption_mode,
            balance_after_minor
        )
        VALUES (%s, %s, %s, %s, %s, %s)
        """,
        (
            event_log_id,
            gift_card_id,
            store_id,
            amount_minor,
            redemption_mode,
            new_balance
        )
    )

    update_processing_status(
        cursor,
        event_log_id,
        "APPLIED",
        booking_date
    )

    return "APPLIED"


def process_loyalty_event(
    cursor,
    event_log_id,
    store_id,
    customer_id,
    event_type,
    points,
    booking_date
):
    cursor.execute(
        """
        INSERT INTO loyalty_accounts (customer_id)
        VALUES (%s)
        ON CONFLICT (customer_id) DO NOTHING
        """,
        (customer_id,)
    )

    cursor.execute(
        """
        SELECT total_earned, total_burned
        FROM loyalty_accounts
        WHERE customer_id = %s
        FOR UPDATE
        """,
        (customer_id,)
    )

    account = cursor.fetchone()

    if account is None:
        raise ValueError("Could not create or find loyalty account")

    total_earned, total_burned = account

    if event_type == "LOYALTY_EARN":
        new_total_earned = total_earned + points
        new_total_burned = total_burned
    else:
        new_total_earned = total_earned
        new_total_burned = total_burned + points

    balance_after = new_total_earned - new_total_burned

    cursor.execute(
        """
        UPDATE loyalty_accounts
        SET total_earned = %s,
            total_burned = %s,
            updated_at = NOW()
        WHERE customer_id = %s
        """,
        (new_total_earned, new_total_burned, customer_id)
    )

    cursor.execute(
        """
        INSERT INTO loyalty_transactions (
            event_log_id,
            customer_id,
            store_id,
            event_type,
            points,
            balance_after
        )
        VALUES (%s, %s, %s, %s, %s, %s)
        """,
        (
            event_log_id,
            customer_id,
            store_id,
            event_type,
            points,
            balance_after
        )
    )

    update_processing_status(
        cursor,
        event_log_id,
        "APPLIED",
        booking_date
    )

    return "APPLIED"


def process_event(cursor, event_log_id):
    cursor.execute(
        """
        SELECT store_id, reference_store_id
        FROM event_log
        WHERE event_log_id = %s
        """,
        (event_log_id,)
    )

    initial_event = cursor.fetchone()

    if initial_event is None:
        return "NOT_FOUND"

    store_id, reference_store_id = initial_event

    store_ids = {store_id}

    if reference_store_id is not None:
        store_ids.add(reference_store_id)

    cursor.execute(
        """
        SELECT store_id
        FROM stores
        WHERE store_id = ANY(%s)
        ORDER BY store_id
        FOR UPDATE
        """,
        (list(store_ids),)
    )

    locked_stores = cursor.fetchall()

    if len(locked_stores) != len(store_ids):
        raise ValueError("Event references an unknown store")

    cursor.execute(
        """
        SELECT
            e.event_log_id,
            e.event_id,
            e.store_id,
            e.terminal_id,
            e.event_type,
            e.amount_minor,
            e.points,
            e.customer_id,
            e.gift_card_id,
            e.is_offline,
            e.occurred_at,
            e.reference_store_id,
            e.reference_terminal_id,
            e.reference_event_id,
            p.processing_status
        FROM event_log e
        JOIN event_processing p
            ON p.event_log_id = e.event_log_id
        WHERE e.event_log_id = %s
        FOR UPDATE OF p, e
        """,
        (event_log_id,)
    )

    event = cursor.fetchone()

    if event is None:
        return "NOT_FOUND"

    (
        event_log_id,
        event_id,
        store_id,
        terminal_id,
        event_type,
        amount_minor,
        points,
        customer_id,
        gift_card_id,
        is_offline,
        occurred_at,
        reference_store_id,
        reference_terminal_id,
        reference_event_id,
        processing_status
    ) = event

    if processing_status in ("APPLIED", "REJECTED"):
        return processing_status

    original_business_date = get_business_date(
        cursor, event_log_id
    )

    booking_date, is_adjustment = get_booking_date(
        cursor,
        store_id,
        original_business_date
    )

    if event_type == "SALE":
        cursor.execute(
            """
            INSERT INTO financial_entries (
                event_log_id,
                store_id,
                business_date,
                original_business_date,
                is_adjustment,
                entry_type,
                amount_minor
            )
            VALUES (%s, %s, %s, %s, %s, 'SALE', %s)
            ON CONFLICT (event_log_id) DO NOTHING
            """,
            (
                event_log_id,
                store_id,
                booking_date,
                original_business_date,
                is_adjustment,
                amount_minor
            )
        )

        update_processing_status(
            cursor,
            event_log_id,
            "APPLIED",
            booking_date
        )

        cursor.execute(
            """
            SELECT e.event_log_id
            FROM event_log e
            JOIN event_processing p
                ON p.event_log_id = e.event_log_id
            WHERE e.event_type IN ('RETURN', 'VOID')
              AND e.reference_store_id = %s
              AND e.reference_terminal_id = %s
              AND e.reference_event_id = %s
              AND p.processing_status = 'PARKED'
            ORDER BY e.occurred_at, e.event_log_id
            """,
            (store_id, terminal_id, event_id)
        )

        parked_events = cursor.fetchall()

        for parked_event in parked_events:
            process_event(cursor, parked_event[0])

        return "APPLIED"

    if event_type in ("RETURN", "VOID"):
        cursor.execute(
            """
            SELECT
                event_log_id,
                event_type,
                amount_minor
            FROM event_log
            WHERE store_id = %s
              AND terminal_id = %s
              AND event_id = %s
            FOR UPDATE
            """,
            (
                reference_store_id,
                reference_terminal_id,
                reference_event_id
            )
        )

        sale = cursor.fetchone()

        if sale is None:
            update_processing_status(
                cursor,
                event_log_id,
                "PARKED",
                booking_date,
                "Referenced sale has not arrived"
            )
            return "PARKED"

        sale_log_id, sale_type, sale_amount = sale

        if sale_type != "SALE":
            update_processing_status(
                cursor,
                event_log_id,
                "REJECTED",
                booking_date,
                "Referenced event is not a sale"
            )
            return "REJECTED"

        cursor.execute(
            """
            SELECT COALESCE(SUM(-amount_minor), 0)
            FROM financial_entries
            WHERE reference_event_log_id = %s
            """,
            (sale_log_id,)
        )

        already_reversed = cursor.fetchone()[0]
        remaining_amount = sale_amount - already_reversed

        if amount_minor > remaining_amount:
            update_processing_status(
                cursor,
                event_log_id,
                "REJECTED",
                booking_date,
                "Return or void exceeds the remaining sale amount"
            )
            return "REJECTED"

        cursor.execute(
            """
            INSERT INTO financial_entries (
                event_log_id,
                store_id,
                business_date,
                original_business_date,
                is_adjustment,
                entry_type,
                amount_minor,
                reference_event_log_id
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                event_log_id,
                store_id,
                booking_date,
                original_business_date,
                is_adjustment,
                event_type,
                -amount_minor,
                sale_log_id
            )
        )

        update_processing_status(
            cursor,
            event_log_id,
            "APPLIED",
            booking_date
        )

        return "APPLIED"

    if event_type == "GIFTCARD_REDEEM":
        return process_gift_card_redemption(
            cursor,
            event_log_id,
            store_id,
            gift_card_id,
            amount_minor,
            is_offline,
            booking_date
        )

    if event_type in ("LOYALTY_EARN", "LOYALTY_BURN"):
        if not customer_id or points is None or points <= 0:
            update_processing_status(
                cursor,
                event_log_id,
                "REJECTED",
                booking_date,
                "A valid customer_id and positive points value are required"
            )
            return "REJECTED"

        return process_loyalty_event(
            cursor,
            event_log_id,
            store_id,
            customer_id,
            event_type,
            points,
            booking_date
        )

    update_processing_status(
        cursor,
        event_log_id,
        "REJECTED",
        booking_date,
        "Unsupported event type"
    )

    return "REJECTED"


def process_pending_events(limit=100):
    if (
        not isinstance(limit, int)
        or isinstance(limit, bool)
        or limit < 1
        or limit > 1000
    ):
        raise ValueError("Limit must be between 1 and 1000")

    results = {
        "processed": 0,
        "applied": 0,
        "parked": 0,
        "rejected": 0
    }

    with get_db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT p.event_log_id
                FROM event_processing p
                JOIN event_log e
                    ON e.event_log_id = p.event_log_id
                WHERE p.processing_status = 'PENDING'
                ORDER BY e.store_id, e.event_log_id
                LIMIT %s
                FOR UPDATE OF p SKIP LOCKED
                """,
                (limit,)
            )

            event_ids = cursor.fetchall()

            for row in event_ids:
                status = process_event(cursor, row[0])

                if status in ("APPLIED", "PARKED", "REJECTED"):
                    results["processed"] += 1
                    results[status.lower()] += 1

    return results
