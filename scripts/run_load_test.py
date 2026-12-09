
import json
import time
import requests
from pathlib import Path


BASE_URL = "http://127.0.0.1:5000"
EVENT_FILE = Path("scripts/generated_events.jsonl")
BATCH_SIZE = 500
PROCESS_LIMIT = 1000


def load_batches():
    batch = []

    with EVENT_FILE.open("r", encoding="utf-8") as file:
        for line in file:
            batch.append(json.loads(line))

            if len(batch) == BATCH_SIZE:
                yield batch
                batch = []

    if batch:
        yield batch


def ingest_events():
    total_received = 0
    total_inserted = 0
    total_duplicates = 0
    batch_count = 0

    for batch in load_batches():
        response = requests.post(
            f"{BASE_URL}/events/batch",
            json={"events": batch},
            timeout=60
        )

        if response.status_code != 200:
            raise RuntimeError(
                f"Ingestion failed: {response.status_code} "
                f"{response.text}"
            )

        result = response.json()

        total_received += result["received"]
        total_inserted += result["inserted"]
        total_duplicates += result["duplicates"]
        batch_count += 1

        if batch_count % 10 == 0:
            print(
                f"Submitted batches: {batch_count} | "
                f"Received: {total_received}"
            )

    return {
        "batches": batch_count,
        "received": total_received,
        "inserted": total_inserted,
        "duplicates": total_duplicates
    }


def process_events():
    total_requests = 0

    for _ in range(120):
        response = requests.post(
            f"{BASE_URL}/events/process",
            json={"limit": PROCESS_LIMIT},
            timeout=120
        )

        if response.status_code != 200:
            raise RuntimeError(
                f"Processing failed: {response.status_code} "
                f"{response.text}"
            )

        total_requests += 1

    return total_requests


def main():
    if not EVENT_FILE.exists():
        raise FileNotFoundError(
            "Generated events file not found. "
            "Run generate_events.py first."
        )

    print("Starting POS ledger load test")

    start_time = time.time()

    ingestion_result = ingest_events()

    print("\nIngestion completed")
    print(ingestion_result)

    print("\nStarting event processing")

    processing_requests = process_events()

    elapsed_time = time.time() - start_time

    print("\nLoad test completed")
    print(f"Processing requests: {processing_requests}")
    print(f"Total time: {elapsed_time:.2f} seconds")
    print(
        f"Average throughput: "
        f"{ingestion_result['received'] / elapsed_time:.2f} "
        f"events/second"
    )


if __name__ == "__main__":
    main()
