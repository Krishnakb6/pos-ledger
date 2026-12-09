
import sys
import time
import uuid
from pathlib import Path
from datetime import datetime, timezone

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db import get_db_connection

BASE_URL = "http://127.0.0.1:5000"


def create_loyalty_event(customer_id, event_type, points, store_id):
    return {
        "event_id": f"PYTEST_LOYALTY_{uuid.uuid4().hex}",
        "store_id": store_id,
        "terminal_id": f"PYTEST_TERM_{store_id}",
        "event_type": event_type,
        "points": points,
        "customer_id": customer_id,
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


def get_loyalty_balance(customer_id):
    with get_db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT total_earned - total_burned
                FROM loyalty_accounts
                WHERE customer_id = %s
            """, (customer_id,))

            result = cursor.fetchone()

    return result[0] if result else None


def test_loyalty_balance_with_negative_result():
    customer_id = f"PYTEST_LOYALTY_{uuid.uuid4().hex}"

    earn_event = create_loyalty_event(
        customer_id, "LOYALTY_EARN", 500, 1
    )
    burn_event = create_loyalty_event(
        customer_id, "LOYALTY_BURN", 600, 2
    )

    submit_event(burn_event)
    submit_event(earn_event)

    burn_status = wait_for_event(burn_event["event_id"])
    earn_status = wait_for_event(earn_event["event_id"])

    assert burn_status == "APPLIED"
    assert earn_status == "APPLIED"
    assert get_loyalty_balance(customer_id) == -100


def test_loyalty_balance_across_multiple_stores():
    customer_id = f"PYTEST_LOYALTY_{uuid.uuid4().hex}"

    events = [
        create_loyalty_event(customer_id, "LOYALTY_EARN", 300, 1),
        create_loyalty_event(customer_id, "LOYALTY_EARN", 200, 2),
        create_loyalty_event(customer_id, "LOYALTY_BURN", 100, 1),
    ]

    for event in events:
        submit_event(event)

    statuses = [
        wait_for_event(event["event_id"])
        for event in events
    ]

    assert all(status == "APPLIED" for status in statuses)
    assert get_loyalty_balance(customer_id) == 400
