
import sys
import time
import statistics
from pathlib import Path
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests

BASE_URL = "http://127.0.0.1:5000"
STORE_ID = 1

DURATION_SECONDS = 30
TARGET_RPS = 50
WORKER_COUNT = 50
BATCH_COUNT = 20
BATCH_SIZE = 50


def query_report():
    start = time.perf_counter()

    try:
        response = requests.get(
            f"{BASE_URL}/stores/{STORE_ID}/daily-totals",
            timeout=15
        )

        elapsed = time.perf_counter() - start

        return {
            "status": response.status_code,
            "latency": elapsed
        }

    except requests.RequestException:
        return {
            "status": 0,
            "latency": time.perf_counter() - start
        }


def ingest_events():
    inserted = 0
    successful_batches = 0

    for batch_number in range(BATCH_COUNT):
        events = []

        for i in range(BATCH_SIZE):
            event_number = batch_number * BATCH_SIZE + i

            events.append({
                "event_id": f"MIXED2_LOAD_{event_number:05d}",
                "store_id": STORE_ID,
                "terminal_id": "MIXED2_TERM_001",
                "event_type": "SALE",
                "amount_minor": 5000,
                "currency": "INR",
                "occurred_at": datetime.now(
                    timezone.utc
                ).isoformat()
            })

        try:
            response = requests.post(
                f"{BASE_URL}/events/batch",
                json={"events": events},
                timeout=30
            )

            response.raise_for_status()

            result = response.json()

            inserted += result.get("inserted", 0)
            successful_batches += 1

        except requests.RequestException as error:
            print(f"Ingestion batch {batch_number} failed: {error}")

        time.sleep(0.1)

    return {
        "successful_batches": successful_batches,
        "inserted": inserted
    }


def main():
    print("Starting mixed workload test")
    print(f"Target reporting rate: {TARGET_RPS} requests/sec")
    print(f"Test duration: {DURATION_SECONDS} seconds")

    futures = []

    query_start = time.perf_counter()

    with ThreadPoolExecutor(max_workers=WORKER_COUNT) as query_pool:
        with ThreadPoolExecutor(max_workers=1) as ingestion_pool:

            ingestion_future = ingestion_pool.submit(ingest_events)

            next_request = query_start
            interval = 1 / TARGET_RPS

            while time.perf_counter() - query_start < DURATION_SECONDS:
                futures.append(
                    query_pool.submit(query_report)
                )

                next_request += interval

                wait_time = next_request - time.perf_counter()

                if wait_time > 0:
                    time.sleep(wait_time)

            query_window = time.perf_counter() - query_start

            results = [
                future.result()
                for future in as_completed(futures)
            ]

            ingestion_result = ingestion_future.result()

    total_requests = len(results)

    successful = sum(
        1 for result in results
        if result["status"] == 200
    )

    failed = total_requests - successful

    latencies = [
        result["latency"]
        for result in results
        if result["status"] == 200
    ]

    p95_latency = (
        statistics.quantiles(latencies, n=100)[94]
        if len(latencies) >= 2
        else 0
    )

    throughput = successful / query_window

    print("\nMIXED WORKLOAD RESULTS")
    print(f"Duration: {query_window:.2f} seconds")
    print(f"Target requests: {TARGET_RPS * DURATION_SECONDS}")
    print(f"Completed queries: {total_requests}")
    print(f"Successful queries: {successful}")
    print(f"Failed queries: {failed}")
    print(f"Query throughput: {throughput:.2f} req/sec")
    print(f"P95 latency: {p95_latency * 1000:.2f} ms")

    print("\nINGESTION RESULTS")
    print(
        f"Successful batches: "
        f"{ingestion_result['successful_batches']}/{BATCH_COUNT}"
    )
    print(f"Events inserted: {ingestion_result['inserted']}")

    passed = (
        successful >= TARGET_RPS * DURATION_SECONDS
        and failed == 0
        and ingestion_result["successful_batches"] == BATCH_COUNT
        and ingestion_result["inserted"] == BATCH_COUNT * BATCH_SIZE
    )

    print("\nRESULT:", "PASS" if passed else "FAIL")


if __name__ == "__main__":
    main()
