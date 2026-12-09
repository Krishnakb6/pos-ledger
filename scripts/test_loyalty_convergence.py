
import sys
from pathlib import Path
from datetime import datetime, timezone

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import requests
from app.db import get_db_connection

BASE_URL = "http://127.0.0.1:5000"

def create_event(event_id, store_id, event_type, customer_id, points):
    return {
        "event_id": event_id,
        "store_id": store_id,
        "terminal_id": f"LOYALTY_TERM_{store_id}",
        "event_type": event_type,
        "amount_minor": 0,
        "points": points,
        "currency": "INR",
        "customer_id": customer_id,
        "occurred_at": datetime.now(timezone.utc).isoformat()
    }


def submit_and_process(event):
    response = requests.post(
        f"{BASE_URL}/events/batch",
        json={"events": [event]},
        timeout=30
    )
    response.raise_for_status()

    process_response = requests.post(
        f"{BASE_URL}/events/process",
        json={"limit": 100},
        timeout=30
    )
    process_response.raise_for_status()

    return process_response.json()


def run_customer_test(customer_id, events):
    for event in events:
        result = submit_and_process(event)
        print(customer_id, event["event_type"], result)


def get_customer_balance(customer_id):
    with get_db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT
                    total_earned,
                    total_burned,
                    total_earned - total_burned AS balance
                FROM loyalty_accounts
                WHERE customer_id = %s
            """, (customer_id,))

            return cursor.fetchone()


def main():
    customer_a = "CONVERGENCE_TEST_A"
    customer_b = "CONVERGENCE_TEST_B"

    earn_a = create_event(
        "CONV_A_EARN",
        1,
        "LOYALTY_EARN",
        customer_a,
        500
    )

    burn_a = create_event(
        "CONV_A_BURN",
        2,
        "LOYALTY_BURN",
        customer_a,
        600
    )

    earn_b = create_event(
        "CONV_B_EARN",
        1,
        "LOYALTY_EARN",
        customer_b,
        500
    )

    burn_b = create_event(
        "CONV_B_BURN",
        2,
        "LOYALTY_BURN",
        customer_b,
        600
    )

    print("Testing Customer A: Earn then Burn")
    run_customer_test(customer_a, [earn_a, burn_a])

    print("\nTesting Customer B: Burn then Earn")
    run_customer_test(customer_b, [burn_b, earn_b])

    balance_a = get_customer_balance(customer_a)
    balance_b = get_customer_balance(customer_b)

    print("\nLOYALTY CONVERGENCE RESULTS")
    print("Customer A:", balance_a)
    print("Customer B:", balance_b)

    expected = (500, 600, -100)

    if balance_a == expected and balance_b == expected:
        print("RESULT: PASS")
    else:
        print("RESULT: FAIL")


if __name__ == "__main__":
    main()
