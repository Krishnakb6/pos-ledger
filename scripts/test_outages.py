
import requests
from datetime import datetime, timedelta, timezone


BASE_URL = "http://127.0.0.1:5000"
OUTAGE_COUNT = 20
BATCH_SIZE = 50


def generate_batch(batch_number):
    events = []

    for i in range(BATCH_SIZE):
        event_number = batch_number * BATCH_SIZE + i

        events.append({
            "event_id": f"OUTAGE_TEST_{event_number:05d}",
            "store_id": 1,
            "terminal_id": "OUTAGE_TERM_001",
            "event_type": "SALE",
            "amount_minor": 1000,
            "points": 0,
            "currency": "INR",
            "occurred_at": (
                datetime.now(timezone.utc)
                - timedelta(minutes=5)
            ).isoformat(),
            "payload": {}
        })

    return events


def submit_batch(events):
    response = requests.post(
        f"{BASE_URL}/events/batch",
        json={"events": events},
        timeout=60
    )

    response.raise_for_status()
    return response.json()


def main():
    successful_retries = 0
    total_inserted = 0
    total_duplicates = 0

    for outage in range(OUTAGE_COUNT):
        batch = generate_batch(outage)

        first_result = submit_batch(batch)

        if first_result["inserted"] != BATCH_SIZE:
            raise RuntimeError(
                f"Unexpected first attempt result: {first_result}"
            )

        retry_result = submit_batch(batch)

        if retry_result["duplicates"] != BATCH_SIZE:
            raise RuntimeError(
                f"Retry did not detect all duplicates: {retry_result}"
            )

        total_inserted += first_result["inserted"]
        total_duplicates += retry_result["duplicates"]
        successful_retries += 1

        print(
            f"Simulated outage {successful_retries}/{OUTAGE_COUNT}: "
            f"retry successful"
        )

    processing = requests.post(
        f"{BASE_URL}/events/process",
        json={"limit": 1000},
        timeout=120
    )

    processing.raise_for_status()

    print("\nOutage test completed")
    print(f"Simulated lost acknowledgements: {successful_retries}")
    print(f"Unique events inserted: {total_inserted}")
    print(f"Duplicate retries detected: {total_duplicates}")
    print(f"Processing result: {processing.json()}")


if __name__ == "__main__":
    main()
