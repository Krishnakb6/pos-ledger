# Test Harness and Validation

## 1. Overview

The test harness validates the POS ledger against the main assessment requirements:

- Duplicate event delivery and idempotent ingestion
- Out-of-order events and orphan return resolution
- Large batch ingestion
- Retry handling after simulated lost acknowledgements
- Concurrent API queries during ingestion
- Atomic batch visibility
- Closed-day immutability
- Gift-card offline redemption limits
- Deterministic read-model rebuilding and snapshot restoration

## 2. Test Scripts

All scripts are located in the `scripts/` directory.

| Script | Purpose |
|---|---|
| `generate_events.py` | Generates 100,000 event deliveries, including duplicates and out-of-order returns. |
| `validate_generated_events.py` | Checks event count, duplicates, references, ordering, and timestamps. |
| `run_load_test.py` | Submits generated events in batches and processes them. |
| `test_outages.py` | Simulates lost acknowledgements and retries the same batches. |
| `test_concurrent_queries.py` | Measures API query performance under concurrent requests. |
| `test_mixed_workload.py` | Runs API queries while event batches are being ingested. |
| `test_batch_atomicity.py` | Checks that partially ingested batches are not visible. |
| `test_closed_day_immutability.py` | Checks that late events are booked as adjustments without changing closed-day totals. |
| `test_gift_card_concurrency.py` | Tests concurrent gift-card redemption attempts. |
| `test_read_model_rebuild.py` | Checks deterministic read-model rebuilding. |
| `test_snapshots.py` | Tests snapshot creation, restoration, and hash verification. |
| `drain_pending_events.py` | Processes remaining pending events. |

## 3. Running the Harness

Start the application and database:

```powershell
docker compose up -d --build
```

Generate the workload:

```powershell
python scripts/generate_events.py
```

Validate the generated events:

```powershell
python scripts/validate_generated_events.py
```

Run the ingestion load test:

```powershell
python scripts/run_load_test.py
```

Run the remaining validation scripts individually:

```powershell
python scripts/test_outages.py
python scripts/test_concurrent_queries.py
python scripts/test_mixed_workload.py
python scripts/test_batch_atomicity.py
python scripts/test_closed_day_immutability.py
python scripts/test_gift_card_concurrency.py
python scripts/test_read_model_rebuild.py
python scripts/test_snapshots.py
```

Drain pending events when required:

```powershell
python scripts/drain_pending_events.py
```

Run the automated test suite:

```powershell
pytest -v
```

## 4. Recorded Validation Results

The following results were observed during testing:

| Validation | Result |
|---|---|
| Generated workload | 100,000 deliveries |
| Unique events | 88,000 |
| Duplicate deliveries | 12,000 |
| Return events | 2,640 |
| Workload validation | All 9 checks passed |
| Load test | 88,000 unique events inserted |
| Load-test throughput | 72.18 events/second |
| Simulated lost acknowledgements | 20 retries handled |
| Concurrent query test | 200 successful requests |
| Mixed workload | 1,500 successful queries at 50 requests/second |
| Mixed workload p95 latency | 405.45 ms |
| Batch atomicity | 20 batches tested; no partial observations |
| Automated tests | 13 passed |

The load test and mixed workload were run separately. Their results should not be interpreted as one combined benchmark.

## 5. Snapshot and Read-Model Validation

Snapshot tests verified that financial entries could be restored and that the resulting read-model hash matched the expected hash.

A benchmark involving 101,007 financial entries recorded:

- Full rebuild: approximately 10.41 seconds
- Snapshot restoration: approximately 11.46 seconds
- Final SHA-256 hashes: matched

Snapshot restoration is therefore validated for consistency, but it was not faster than a full rebuild in this benchmark.

## 6. Testing Limitations

- The outage test simulates lost acknowledgements and retries; it does not simulate a complete database crash or failover.
- Snapshot restoration should be performed while event processing is paused.
- The loyalty implementation uses centralized aggregate counters. It does not implement a decentralized CRDT.
- The recorded performance results are from the tested local Docker environment and are not production capacity guarantees.