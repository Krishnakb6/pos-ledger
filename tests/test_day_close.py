
import sys
import time
import uuid
from pathlib import Path
from datetime import date, datetime, timedelta, time as dt_time, timezone

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db import get_db_connection

BASE_URL = "http://127.0.0.1:5000"
STORE_ID = 1


def get_unclosed_date():
    with get_db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT business_date
                FROM store_day_closures
                WHERE store_id = %s
            """, (STORE_ID,))

            closed_dates = {row[0] for row in cursor.fetchall()}

    candidate = date.today() + timedelta(days=90)

    while candidate in closed_dates:
        candidate += timedelta(days=1)

    return candidate


def close_business_day(test_date):
    return requests.post(
        f"{BASE_URL}/stores/{STORE_ID}/close-day",
        json={"business_date": test_date.isoformat()},
        timeout=30
    )


def wait_for_event(event_id):
    for _ in range(120):
        response = requests.post(
            f"{BASE_URL}/events/process",
            json={"limit": 1000},
            timeout=120
        )
        response.raise_for_status()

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

        if result and result[0] in ("APPLIED", "REJECTED", "PARKED"):
            return result[0]

        time.sleep(1)

    raise TimeoutError(f"Event processing timed out: {event_id}")


def test_close_business_day():
    test_date = get_unclosed_date()

    response = close_business_day(test_date)

    assert response.status_code == 200


def test_duplicate_day_close_is_rejected():
    test_date = get_unclosed_date()

    first = close_business_day(test_date)
    second = close_business_day(test_date)

    assert first.status_code == 200
    assert second.status_code == 409


def test_late_sale_becomes_adjustment():
    test_date = get_unclosed_date()
    event_id = f"PYTEST_LATE_{uuid.uuid4().hex}"

    close_response = close_business_day(test_date)

    assert close_response.status_code == 200

    occurred_at = datetime.combine(
        test_date,
        dt_time(12, 0),
        tzinfo=timezone.utc
    )

    event = {
        "event_id": event_id,
        "store_id": STORE_ID,
        "terminal_id": "PYTEST_LATE_TERM",
        "event_type": "SALE",
        "amount_minor": 25000,
        "currency": "INR",
        "occurred_at": occurred_at.isoformat()
    }

    ingest_response = requests.post(
        f"{BASE_URL}/events/batch",
        json={"events": [event]},
        timeout=30
    )

    ingest_response.raise_for_status()

    assert ingest_response.json()["inserted"] == 1
    assert wait_for_event(event_id) == "APPLIED"

    with get_db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT
                    f.original_business_date,
                    f.business_date,
                    f.is_adjustment,
                    f.amount_minor
                FROM financial_entries f
                JOIN event_log e
                    ON e.event_log_id = f.event_log_id
                WHERE e.event_id = %s
            """, (event_id,))

            result = cursor.fetchone()

    assert result is not None
    assert result[0] == test_date
    assert result[1] > test_date
    assert result[2] is True
    assert result[3] == 25000
