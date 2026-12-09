
import json
from collections import Counter
from pathlib import Path

import sys
from pathlib import Path

sys.path.insert(
    0,
    str(Path(__file__).resolve().parents[1])
)

from app.db import get_db_connection


EVENT_FILE = Path("scripts/generated_events.jsonl")


def load_expected_results():
    events = {}

    with EVENT_FILE.open("r", encoding="utf-8") as file:
        for line in file:
            event = json.loads(line)

            key = (
                event["store_id"],
                event["terminal_id"],
                event["event_id"]
            )

            events[key] = event

    expected_sales = sum(
        event["amount_minor"]
        for event in events.values()
        if event["event_type"] == "SALE"
    )

    expected_returns = sum(
        event["amount_minor"]
        for event in events.values()
        if event["event_type"] == "RETURN"
    )

    return {
        "unique_events": len(events),
        "sales": expected_sales,
        "returns": expected_returns,
        "net_sales": expected_sales - expected_returns
    }


def load_actual_results():
    with get_db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT
                    p.processing_status,
                    COUNT(*)
                FROM event_processing p
                JOIN event_log e
                    ON e.event_log_id = p.event_log_id
                WHERE e.event_id LIKE 'LOAD_%'
                GROUP BY p.processing_status
            """)

            statuses = dict(cursor.fetchall())

            cursor.execute("""
                SELECT
                    COUNT(*),
                    COALESCE(
                        SUM(f.amount_minor), 0
                    )
                FROM financial_entries f
                JOIN event_log e
                    ON e.event_log_id = f.event_log_id
                WHERE e.event_id LIKE 'LOAD2_%'
            """)

            entry_count, net_sales = cursor.fetchone()

            cursor.execute("""
                SELECT
                    e.event_type,
                    COUNT(*),
                    COALESCE(SUM(f.amount_minor), 0)
                FROM financial_entries f
                JOIN event_log e
                    ON e.event_log_id = f.event_log_id
                WHERE e.event_id LIKE 'LOAD_%'
                GROUP BY e.event_type
            """)

            financial_totals = {
                event_type: {
                    "count": count,
                    "amount": amount
                }
                for event_type, count, amount in cursor.fetchall()
            }

    return {
        "statuses": statuses,
        "entry_count": entry_count,
        "net_sales": net_sales,
        "financial_totals": financial_totals
    }


def main():
    expected = load_expected_results()
    actual = load_actual_results()

    checks = {
        "unique_event_count": (
            expected["unique_events"] == 100000
        ),
        "all_events_applied": (
            actual["statuses"].get("APPLIED", 0)
            == expected["unique_events"]
        ),
        "no_parked_events": (
            actual["statuses"].get("PARKED", 0) == 0
        ),
        "no_rejected_events": (
            actual["statuses"].get("REJECTED", 0) == 0
        ),
        "financial_entry_count": (
            actual["entry_count"] == expected["unique_events"]
        ),
        "sales_total": (
            actual["financial_totals"].get(
                "SALE", {}
            ).get("amount", 0) == expected["sales"]
        ),
        "return_total": (
            actual["financial_totals"].get(
                "RETURN", {}
            ).get("amount", 0) == -expected["returns"]
        ),
        "net_sales_total": (
            actual["net_sales"] == expected["net_sales"]
        )
    }

    print("\nEXPECTED RESULTS")
    print(expected)

    print("\nACTUAL RESULTS")
    print(actual)

    print("\nINVARIANT CHECKS")

    for name, passed in checks.items():
        print(f"{name}: {'PASS' if passed else 'FAIL'}")

    print(
        "\nOVERALL:",
        "PASS" if all(checks.values()) else "FAIL"
    )

    if not all(checks.values()):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
