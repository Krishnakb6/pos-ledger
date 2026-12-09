
import sys
import time
import uuid
from pathlib import Path
from datetime import datetime, timezone

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db import get_db_connection

BASE_URL = "http://127.0.0.1:5000"
STORE_ID = 1


def create_gift_card():
    gift_card_id = f"PYTEST_GC_{uuid.uuid4().hex}"

    with get_db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute("""
                INSERT INTO gift_cards (
                    gift_card_id,
                    balance_minor,
                    offline_hard_limit_minor
                )
                VALUES (%s, 50000, 10000)
            """, (gift_card_id,))

            cursor.execute("""
                INSERT INTO gift_card_store_limits (
                    gift_card_id,
                    store_id,
                    allocated_limit_minor
                )
                VALUES (%s, %s, 8000)
            """, (gift_card_id, STORE_ID))

    return gift_card_id


def create_redemption(gift_card_id, event_id, amount):
    return {
        "event_id": event_id,
        "store_id": STORE_ID,
        "terminal_id": "PYTEST_GC_TERM",
        "event_type": "GIFTCARD_REDEEM",
        "amount_minor": amount,
        "currency": "INR",
        "gift_card_id": gift_card_id,
        "is_offline": True,
        "occurred_at": datetime.now(timezone.utc).isoformat()
    }


def submit_event(event):
    response = requests.post(
        f"{BASE_URL}/events/batch",
        json={"events": [event]},
        timeout=30
    )

    response.raise_for_status()
    return response.json()


def wait_for_status(event_id):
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


def test_valid_offline_redemption():
    gift_card_id = create_gift_card()
    event_id = f"PYTEST_GC_VALID_{uuid.uuid4().hex}"

    event = create_redemption(gift_card_id, event_id, 5000)

    result = submit_event(event)

    assert result["inserted"] == 1

    status = wait_for_status(event_id)

    assert status == "APPLIED"


def test_offline_allocation_limit():
    gift_card_id = create_gift_card()

    first_event_id = f"PYTEST_GC_FIRST_{uuid.uuid4().hex}"
    second_event_id = f"PYTEST_GC_SECOND_{uuid.uuid4().hex}"

    first_event = create_redemption(
        gift_card_id,
        first_event_id,
        5000
    )

    second_event = create_redemption(
        gift_card_id,
        second_event_id,
        5000
    )

    submit_event(first_event)
    first_status = wait_for_status(first_event_id)

    submit_event(second_event)
    second_status = wait_for_status(second_event_id)

    assert first_status == "APPLIED"
    assert second_status == "REJECTED"


def test_duplicate_redemption_is_ignored():
    gift_card_id = create_gift_card()
    event_id = f"PYTEST_GC_DUP_{uuid.uuid4().hex}"

    event = create_redemption(gift_card_id, event_id, 3000)

    first_result = submit_event(event)
    status = wait_for_status(event_id)
    second_result = submit_event(event)

    assert first_result["inserted"] == 1
    assert status == "APPLIED"
    assert second_result["inserted"] == 0
    assert second_result["duplicates"] == 1

    with get_db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT COUNT(*)
                FROM gift_card_transactions gt
                JOIN event_log e
                    ON e.event_log_id = gt.event_log_id
                WHERE e.event_id = %s
            """, (event_id,))

            transaction_count = cursor.fetchone()[0]

    assert transaction_count == 1
