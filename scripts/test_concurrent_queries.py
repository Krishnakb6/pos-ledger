
import time
import threading
import requests
from concurrent.futures import ThreadPoolExecutor


BASE_URL = "http://127.0.0.1:5000"
REQUEST_COUNT = 200
WORKERS = 10

results = []
lock = threading.Lock()


def send_request():
    start = time.perf_counter()

    try:
        response = requests.get(
            f"{BASE_URL}/health",
            timeout=10
        )

        elapsed = time.perf_counter() - start

        with lock:
            results.append({
                "status": response.status_code,
                "latency": elapsed
            })

    except requests.RequestException:
        with lock:
            results.append({
                "status": 0,
                "latency": 0
            })


def main():
    start = time.perf_counter()

    with ThreadPoolExecutor(max_workers=WORKERS) as executor:
        list(executor.map(
            lambda _: send_request(),
            range(REQUEST_COUNT)
        ))

    total_time = time.perf_counter() - start

    successful = [
        result for result in results
        if result["status"] == 200
    ]

    latencies = sorted(
        result["latency"] for result in successful
    )

    p95 = (
        latencies[int(len(latencies) * 0.95) - 1]
        if latencies else 0
    )

    print("\nConcurrent query test")
    print(f"Total requests: {REQUEST_COUNT}")
    print(f"Successful requests: {len(successful)}")
    print(f"Failed requests: {REQUEST_COUNT - len(successful)}")
    print(f"Total time: {total_time:.2f} seconds")
    print(f"Throughput: {REQUEST_COUNT / total_time:.2f} req/sec")
    print(f"P95 latency: {p95 * 1000:.2f} ms")


if __name__ == "__main__":
    main()
