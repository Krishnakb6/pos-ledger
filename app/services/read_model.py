import hashlib
import json

from app.db import get_db_connection


def calculate_read_model_hash(cursor):
    cursor.execute("""
        SELECT
            store_id,
            business_date,
            total_sales_minor,
            total_returns_minor,
            total_voids_minor,
            net_sales_minor,
            entry_count
        FROM store_day_totals
        ORDER BY store_id, business_date
    """)

    rows = cursor.fetchall()

    canonical_rows = [
        [
            row[0],
            row[1].isoformat(),
            row[2],
            row[3],
            row[4],
            row[5],
            row[6]
        ]
        for row in rows
    ]

    serialized = json.dumps(
        canonical_rows,
        separators=(",", ":"),
        ensure_ascii=True
    )

    return hashlib.sha256(
        serialized.encode("utf-8")
    ).hexdigest()


def rebuild_financial_entries(cursor):
    cursor.execute("DELETE FROM financial_entries")

    cursor.execute("""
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
        SELECT
            e.event_log_id,
            e.store_id,
            p.business_date,
            (
                (e.occurred_at AT TIME ZONE s.timezone)
                - INTERVAL '2 hours'
            )::date,
            p.business_date <> (
                (e.occurred_at AT TIME ZONE s.timezone)
                - INTERVAL '2 hours'
            )::date,
            e.event_type,
            CASE
                WHEN e.event_type = 'SALE'
                    THEN e.amount_minor
                ELSE -e.amount_minor
            END,
            sale.event_log_id
        FROM event_log e
        JOIN event_processing p
            ON p.event_log_id = e.event_log_id
        JOIN stores s
            ON s.store_id = e.store_id
        LEFT JOIN event_log sale
            ON sale.store_id = e.reference_store_id
            AND sale.terminal_id = e.reference_terminal_id
            AND sale.event_id = e.reference_event_id
            AND sale.event_type = 'SALE'
        WHERE p.processing_status = 'APPLIED'
            AND p.business_date IS NOT NULL
            AND e.event_type IN ('SALE', 'RETURN', 'VOID')
        ORDER BY e.event_log_id
    """)

    return cursor.rowcount


def rebuild_store_day_totals(cursor):
    cursor.execute("DELETE FROM store_day_totals")

    cursor.execute("""
        INSERT INTO store_day_totals (
            store_id,
            business_date,
            total_sales_minor,
            total_returns_minor,
            total_voids_minor,
            net_sales_minor,
            entry_count
        )
        SELECT
            store_id,
            business_date,
            COALESCE(
                SUM(amount_minor) FILTER (
                    WHERE entry_type = 'SALE'
                ), 0
            ),
            COALESCE(
                SUM(-amount_minor) FILTER (
                    WHERE entry_type = 'RETURN'
                ), 0
            ),
            COALESCE(
                SUM(-amount_minor) FILTER (
                    WHERE entry_type = 'VOID'
                ), 0
            ),
            COALESCE(SUM(amount_minor), 0),
            COUNT(*)
        FROM financial_entries
        GROUP BY store_id, business_date
        ORDER BY store_id, business_date
    """)

    return cursor.rowcount


def rebuild_all_read_models():
    with get_db_connection() as connection:
        with connection.cursor() as cursor:
            financial_rows = rebuild_financial_entries(cursor)
            total_rows = rebuild_store_day_totals(cursor)

            read_model_hash = calculate_read_model_hash(cursor)

    return {
        "financial_entries_rebuilt": financial_rows,
        "store_day_totals_rebuilt": total_rows,
        "sha256": read_model_hash
    }


def get_store_day_totals_hash():
    with get_db_connection() as connection:
        with connection.cursor() as cursor:
            return calculate_read_model_hash(cursor)


def rebuild_and_verify():
    before_hash = get_store_day_totals_hash()

    result = rebuild_all_read_models()

    after_hash = get_store_day_totals_hash()

    passed = (
        before_hash
        == result["sha256"]
        == after_hash
    )

    return {
        "before_hash": before_hash,
        "rebuild_hash": result["sha256"],
        "after_hash": after_hash,
        "financial_entries_rebuilt": result["financial_entries_rebuilt"],
        "store_day_totals_rebuilt": result["store_day_totals_rebuilt"],
        "passed": passed
    }


def calculate_snapshot_hash(cursor, snapshot_id):
    cursor.execute("""
        SELECT
            event_log_id,
            store_id,
            business_date,
            original_business_date,
            is_adjustment,
            entry_type,
            amount_minor,
            reference_event_log_id
        FROM financial_snapshot_entries
        WHERE snapshot_id = %s
        ORDER BY event_log_id
    """, (snapshot_id,))

    rows = cursor.fetchall()

    canonical_rows = [
        [
            row[0],
            row[1],
            row[2].isoformat(),
            row[3].isoformat(),
            row[4],
            row[5],
            row[6],
            row[7]
        ]
        for row in rows
    ]

    serialized = json.dumps(
        canonical_rows,
        separators=(",", ":"),
        ensure_ascii=True
    )

    return hashlib.sha256(
        serialized.encode("utf-8")
    ).hexdigest()


def create_snapshot():
    with get_db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ"
            )

            cursor.execute("""
                SELECT
                    COALESCE(MAX(event_log_id), 0),
                    COUNT(*)
                FROM event_log
            """)

            max_event_log_id, event_count = cursor.fetchone()

            cursor.execute("""
                INSERT INTO financial_snapshots (
                    event_count,
                    entry_count,
                    snapshot_hash,
                    max_event_log_id,
                    checkpoint_created_at
                )
                VALUES (%s, 0, '', %s, NOW())
                RETURNING snapshot_id
            """, (event_count, max_event_log_id))

            snapshot_id = cursor.fetchone()[0]

            cursor.execute("""
                INSERT INTO financial_snapshot_entries (
                    snapshot_id,
                    event_log_id,
                    store_id,
                    business_date,
                    original_business_date,
                    is_adjustment,
                    entry_type,
                    amount_minor,
                    reference_event_log_id
                )
                SELECT
                    %s,
                    event_log_id,
                    store_id,
                    business_date,
                    original_business_date,
                    is_adjustment,
                    entry_type,
                    amount_minor,
                    reference_event_log_id
                FROM financial_entries
                ORDER BY event_log_id
            """, (snapshot_id,))

            cursor.execute("""
                SELECT COUNT(*)
                FROM financial_snapshot_entries
                WHERE snapshot_id = %s
            """, (snapshot_id,))

            entry_count = cursor.fetchone()[0]

            snapshot_hash = calculate_snapshot_hash(
                cursor,
                snapshot_id
            )

            cursor.execute("""
                UPDATE financial_snapshots
                SET
                    entry_count = %s,
                    snapshot_hash = %s
                WHERE snapshot_id = %s
            """, (
                entry_count,
                snapshot_hash,
                snapshot_id
            ))

            return {
                "snapshot_id": snapshot_id,
                "max_event_log_id": max_event_log_id,
                "event_count": event_count,
                "entry_count": entry_count,
                "sha256": snapshot_hash
            }


def restore_snapshot(snapshot_id):
    with get_db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ"
            )

            cursor.execute("""
                SELECT
                    snapshot_id,
                    entry_count,
                    snapshot_hash,
                    max_event_log_id
                FROM financial_snapshots
                WHERE snapshot_id = %s
            """, (snapshot_id,))

            snapshot = cursor.fetchone()

            if snapshot is None:
                raise ValueError("Snapshot not found")

            (
                snapshot_id,
                entry_count,
                expected_hash,
                max_event_log_id
            ) = snapshot

            actual_hash = calculate_snapshot_hash(
                cursor,
                snapshot_id
            )

            if actual_hash != expected_hash:
                raise ValueError("Snapshot hash verification failed")

            cursor.execute("DELETE FROM financial_entries")

            cursor.execute("""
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
                SELECT
                    event_log_id,
                    store_id,
                    business_date,
                    original_business_date,
                    is_adjustment,
                    entry_type,
                    amount_minor,
                    reference_event_log_id
                FROM financial_snapshot_entries
                WHERE snapshot_id = %s
                ORDER BY event_log_id
            """, (snapshot_id,))

            cursor.execute("""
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
                SELECT
                    e.event_log_id,
                    e.store_id,
                    p.business_date,
                    (
                        e.occurred_at AT TIME ZONE s.timezone
                        - INTERVAL '2 hours'
                    )::date,
                    p.business_date <> (
                        e.occurred_at AT TIME ZONE s.timezone
                        - INTERVAL '2 hours'
                    )::date,
                    e.event_type,
                    CASE
                        WHEN e.event_type = 'SALE'
                            THEN e.amount_minor
                        ELSE -e.amount_minor
                    END,
                    sale.event_log_id
                FROM event_log e
                JOIN event_processing p
                    ON p.event_log_id = e.event_log_id
                JOIN stores s
                    ON s.store_id = e.store_id
                LEFT JOIN event_log sale
                    ON sale.store_id = e.reference_store_id
                    AND sale.terminal_id = e.reference_terminal_id
                    AND sale.event_id = e.reference_event_id
                    AND sale.event_type = 'SALE'
                WHERE p.processing_status = 'APPLIED'
                    AND p.business_date IS NOT NULL
                    AND e.event_type IN ('SALE', 'RETURN', 'VOID')
                    AND NOT EXISTS (
                        SELECT 1
                        FROM financial_entries f
                        WHERE f.event_log_id = e.event_log_id
                    )
            """)

            cursor.execute("""
                SELECT COUNT(*)
                FROM financial_entries
            """)

            total_entries = cursor.fetchone()[0]

            rebuild_store_day_totals(cursor)

            final_hash = calculate_read_model_hash(cursor)

            cursor.execute("""
                SELECT COUNT(*)
                FROM store_day_totals
            """)

            totals_rows_rebuilt = cursor.fetchone()[0]

            return {
                "snapshot_id": snapshot_id,
                "checkpoint_event_id": max_event_log_id,
                "restored_entries": entry_count,
                "replayed_entries": total_entries - entry_count,
                "total_entries": total_entries,
                "totals_rows_rebuilt": totals_rows_rebuilt,
                "sha256": final_hash
            }


def restore_latest_snapshot():
    with get_db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT snapshot_id
                FROM financial_snapshots
                ORDER BY created_at DESC, snapshot_id DESC
                LIMIT 1
            """)

            result = cursor.fetchone()

    if result is None:
        raise ValueError("No snapshots are available")

    return restore_snapshot(result[0])