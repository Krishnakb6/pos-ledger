
import sys
import time
from pathlib import Path
from datetime import date, datetime, timedelta, timezone

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db import get_db_connection

BASE_URL = "http://127.0.0.1:5000"
STORE_ID = 1
AMOUNT_MINOR = 25000

test_date = date.today() + timedelta(days=30)
event_id = f"CLOSED_DAY_TEST_{datetime.now().strftime('%Y%m%d%H%M%S%f')}"


def is_day_closed():
    with get_db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT 1
                FROM store_day_closures
                WHERE store_id = %s
                  AND business_date = %s
            """, (STORE_ID, test_date))

            return cursor.fetchone() is not None


def get_day_totals():
    with get_db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT
                    COUNT(*),
                    COALESCE(SUM(amount_minor), 0)
                FROM financial_entries
                WHERE store_id = %s
                  AND business_date = %s
            """, (STORE_ID, test_date))

            return cursor.fetchone()


def get_event_status():
    with get_db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT p.processing_status
                FROM event_log e
                JOIN event_processing p
                    ON p.event_log_id = e.event_log_id
                WHERE e.event_id = %s
            """, (event_id,))

            result = cursor.fetchone()
            return result[0] if result else None


def get_financial_entry():
    with get_db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT
                    f.business_date,
                    f.original_business_date,
                    f.is_adjustment,
                    f.amount_minor
                FROM financial_entries f
                JOIN event_log e
                    ON e.event_log_id = f.event_log_id
                WHERE e.event_id = %s
            """, (event_id,))

            return cursor.fetchone()


def main():
    print("TEST DATE:", test_date)

    before_totals = get_day_totals()

    if is_day_closed():
        print("Business day is already closed. Reusing it.")
    else:
        print("\nClosing business day")

        close_response = requests.post(
            f"{BASE_URL}/stores/{STORE_ID}/close-day",
            json={"business_date": test_date.isoformat()},
            timeout=30
        )

        print("Close response:", close_response.status_code)
        close_response.raise_for_status()

    local_timezone = timezone(timedelta(hours=5, minutes=30))

    occurred_at = datetime.combine(
        test_date,
        datetime.min.time().replace(hour=10),
        tzinfo=local_timezone
    )

    event = {
        "event_id": event_id,
        "store_id": STORE_ID,
        "terminal_id": "CLOSED_DAY_TEST_TERM",
        "event_type": "SALE",
        "amount_minor": AMOUNT_MINOR,
        "currency": "INR",
        "occurred_at": occurred_at.isoformat()
    }

    print("\nSubmitting late sale")

    ingest_response = requests.post(
        f"{BASE_URL}/events/batch",
        json={"events": [event]},
        timeout=30
    )

    ingest_response.raise_for_status()
    print("Ingestion:", ingest_response.json())

    print("\nProcessing event")

    status = None

    for attempt in range(120):
        process_response = requests.post(
            f"{BASE_URL}/events/process",
            json={"limit": 1000},
            timeout=120
        )

        process_response.raise_for_status()

        status = get_event_status()

        if status in ("APPLIED", "REJECTED", "PARKED"):
            break

        time.sleep(1)

    print("Event status:", status)

    if status != "APPLIED":
        raise SystemExit("Event was not successfully applied")

    entry = get_financial_entry()
    after_totals = get_day_totals()

    print("\nCLOSED DAY IMMUTABILITY RESULTS")
    print("Original business date:", test_date)
    print("Financial entry:", entry)
    print("Before closing-day totals:", before_totals)
    print("After processing totals:", after_totals)

    if entry is None:
        raise SystemExit("Financial entry not found")

    booking_date, original_date, is_adjustment, amount = entry

    checks = {
        "event_applied": status == "APPLIED",
        "original_date_preserved": original_date == test_date,
        "booked_after_closed_day": booking_date > test_date,
        "adjustment_flag": is_adjustment is True,
        "amount_correct": amount == AMOUNT_MINOR,
        "closed_day_unchanged": before_totals == after_totals
    }

    print("\nINVARIANT CHECKS")

    for name, passed in checks.items():
        print(f"{name}: {'PASS' if passed else 'FAIL'}")

    if all(checks.values()):
        print("\nOVERALL: PASS")
    else:
        raise SystemExit("\nOVERALL: FAIL")


if __name__ == "__main__":
    main()
