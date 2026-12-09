
import time
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.read_model import (
    create_snapshot,
    restore_snapshot,
    rebuild_all_read_models,
    get_store_day_totals_hash
)


def benchmark_full_rebuild():
    start = time.perf_counter()

    result = rebuild_all_read_models()

    elapsed = time.perf_counter() - start

    return {
        "time_seconds": elapsed,
        "sha256": result["sha256"],
        "financial_entries": result["financial_entries_rebuilt"]
    }


def benchmark_snapshot_restore(snapshot_id):
    start = time.perf_counter()

    result = restore_snapshot(snapshot_id)

    elapsed = time.perf_counter() - start

    return {
        "time_seconds": elapsed,
        "sha256": result["sha256"],
        "financial_entries": result["total_entries"]
    }


def main():
    print("Creating benchmark snapshot")

    snapshot = create_snapshot()
    snapshot_id = snapshot["snapshot_id"]

    print(f"Snapshot ID: {snapshot_id}")

    print("\nRunning full rebuild benchmark")

    full_result = benchmark_full_rebuild()

    print("\nRunning snapshot restore benchmark")

    snapshot_result = benchmark_snapshot_restore(snapshot_id)

    hashes_match = (
        full_result["sha256"]
        == snapshot_result["sha256"]
    )

    print("\nSNAPSHOT BENCHMARK RESULTS")

    print(
        f"Full rebuild time: "
        f"{full_result['time_seconds']:.4f} seconds"
    )

    print(
        f"Snapshot restore time: "
        f"{snapshot_result['time_seconds']:.4f} seconds"
    )

    print(
        f"Full rebuild entries: "
        f"{full_result['financial_entries']}"
    )

    print(
        f"Snapshot restore entries: "
        f"{snapshot_result['financial_entries']}"
    )

    print(f"Hashes match: {hashes_match}")

    if not hashes_match:
        raise SystemExit("Benchmark verification failed")

    print("RESULT: PASS")


if __name__ == "__main__":
    main()
