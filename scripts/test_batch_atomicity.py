
import sys
import time
import threading
import requests

from pathlib import Path
from datetime import datetime, timezone

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db import get_db_connection


BASE_URL = "http://127.0.0.1:5000"
BATCH_COUNT = 20
BATCH_SIZE = 50
PREFIX = "ATOMIC2_TEST_"

observed_counts = []
lock = threading.Lock()
writer_finished = threading.Event()


def generate_batch(batch_number):
    events = []

    for i in range(BATCH_SIZE):
        event_number = batch_number * BATCH_SIZE + i

        events.append({
            "event_id": f"{PREFIX}{event_number:05d}",
            "store_id": 1,
            "terminal_id": "ATOMIC2_TERM_001",
            "event_type": "SALE",
            "amount_minor": 1000,
            "points": 0,
            "currency": "INR",
            "occurred_at": datetime.now(
                timezone.utc
            ).isoformat(),
            "payload": {}
        })

    return events


def read_batch_counts():
    while not writer_finished.is_set():
        with get_db_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute("""
                    SELECT
                        (
                            substring(
                                e.event_id
                                FROM 'ATOMIC2_TEST_([0-9]+)'
                            )::BIGINT / %s
                        )::INTEGER AS batch_number,
                        COUNT(e.event_log_id),
                        COUNT(p.event_log_id)
                    FROM event_log e
                    LEFT JOIN event_processing p
                        ON p.event_log_id = e.event_log_id
                    WHERE e.event_id LIKE %s
                    GROUP BY batch_number
                """, (BATCH_SIZE, PREFIX + "%"))

                rows = cursor.fetchall()

        with lock:
            observed_counts.append(rows)

        time.sleep(0.005)


def write_batches():
    for batch_number in range(BATCH_COUNT):
        response = requests.post(
            f"{BASE_URL}/events/batch",
            json={"events": generate_batch(batch_number)},
            timeout=60
        )

        response.raise_for_status()

        result = response.json()

        if result["inserted"] != BATCH_SIZE:
            raise RuntimeError(
                f"Unexpected batch result: {result}"
            )


def main():
    reader = threading.Thread(target=read_batch_counts)
    reader.start()

    try:
        write_batches()
    finally:
        writer_finished.set()
        reader.join()

    invalid_observations = []

    for observation in observed_counts:
        for batch_number, event_count, processing_count in observation:
            if event_count not in (0, BATCH_SIZE):
                invalid_observations.append(
                    (batch_number, event_count, processing_count)
                )

            if processing_count != event_count:
                invalid_observations.append(
                    (batch_number, event_count, processing_count)
                )

    print("\nBATCH ATOMICITY TEST")
    print(f"Batches submitted: {BATCH_COUNT}")
    print(f"Events per batch: {BATCH_SIZE}")
    print(f"Reader observations: {len(observed_counts)}")
    print(f"Invalid partial observations: {len(invalid_observations)}")

    if invalid_observations:
        print("Examples:", invalid_observations[:10])
        print("RESULT: FAIL")
        raise SystemExit(1)

    print("RESULT: PASS")


if __name__ == "__main__":
    main()
