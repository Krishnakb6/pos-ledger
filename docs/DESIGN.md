# POS Ledger — System Design Document

## 1. Overview & Assumptions

POS Ledger is an offline-first point-of-sale event processing and financial ledger system backed by PostgreSQL 17 and a Python/Flask API. Stores continue operating during network outages and submit buffered events in batches once connectivity returns.

**Key Assumptions:**
- **Immutable Event Identity:** Every terminal event is uniquely identified by `(store_id, terminal_id, event_id)` and carries a timezone-aware ISO-8601 `occurred_at` timestamp.
- **Integer Minor Units:** All monetary amounts (`amount_minor`) are stored as 64-bit integers (`BIGINT`) to avoid floating-point rounding errors. Loyalty uses integer `points`.
- **Business Day Boundary:** A store's business date is derived from `occurred_at` in the store's configured IANA timezone minus a 2-hour offset (`(occurred_at AT TIME ZONE timezone - INTERVAL '2 hours')::date`), accommodating late-night shifts.
- **Pre-Allocated Offline Risk:** Offline gift-card redemptions are bounded by per-store allocations (`gift_card_store_limits`) and a card-level `offline_hard_limit_minor`.
- **Single-Region ACID Store:** A single PostgreSQL 17 instance provides ACID transactions, row-level locking (`FOR UPDATE` / `SKIP LOCKED`), and `REPEATABLE READ` isolation.

---

## 2. Component Architecture

```mermaid
flowchart LR
    T[POS Terminals] -->|POST /events/batch| API[Flask Ingestion API]
    API -->|Atomic Tx + ON CONFLICT| EL[(event_log & event_processing)]
    W[Caller / Scheduler] -->|POST /events/process| EP[Event Processor]
    EP -->|SKIP LOCKED + Store Lock| EL
    EP -->|SALE / RETURN / VOID| FE[(financial_entries)]
    EP -->|GIFTCARD_REDEEM| GC[(gift_cards & limits)]
    EP -->|LOYALTY_EARN / BURN| LY[(loyalty_accounts & tx)]
    M[Store Manager] -->|POST /stores/:id/close-day| DC[Day Close API]
    DC -->|Lock store + Insert| SDC[(store_day_closures)]
    RM[Read Model & Snapshots] -->|Rebuild / Snapshot| FE
    RM --> SDT[(store_day_totals)]
    RM --> SNAP[(financial_snapshots)]
    R[Reporting Client] -->|GET /stores/:id/daily-totals| RPT[Reports API]
    RPT --> SDT
```

**Components (`app/`):**
- **Ingestion API (`routes/events.py`):** Validates batch schemas and ingests events idempotently into `event_log` and `event_processing`.
- **Event Processor (`services/event_processor.py`, `routes/processing.py`):** Claims `PENDING` events, enforces business rules, resolves or parks out-of-order reversals, and updates domain tables.
- **Day Close API (`routes/day_close.py`):** Computes day totals and records immutable closures in `store_day_closures`.
- **Read Model & Snapshots (`services/read_model.py`, `routes/reports.py`):** Rebuilds `store_day_totals` from `financial_entries`, verifies determinism via SHA-256, and creates/restores `financial_snapshots`.

---

## 3. Data Model

The PostgreSQL schema (`database/init/`) separates the immutable event log from processing state, financial ledger, domain balances, and derived read models:

| Domain | Tables | Key Constraints & Purpose |
|---|---|---|
| **Ingestion & State** | `stores`, `event_log`, `event_processing` | `UNIQUE (store_id, terminal_id, event_id)` on `event_log`; `CHECK` constraints enforce valid `event_type`, positive `amount_minor` vs. `points`, and required reference/card/customer IDs. `event_processing` tracks `PENDING`, `PARKED`, `APPLIED`, or `REJECTED`. |
| **Ledger & Day Close** | `store_day_closures`, `financial_entries` | `store_day_closures` PK `(store_id, business_date)`. `financial_entries` has `UNIQUE (event_log_id)`, signed `amount_minor`, `business_date`, `original_business_date`, `is_adjustment`, and `reference_event_log_id`. |
| **Gift Cards** | `gift_cards`, `gift_card_store_limits`, `gift_card_transactions` | `gift_cards` holds `balance_minor` and `offline_hard_limit_minor`. `gift_card_store_limits` enforces `redeemed_minor <= allocated_limit_minor`. `gift_card_transactions` logs `ONLINE`/`OFFLINE` redemptions with `UNIQUE (event_log_id)`. |
| **Loyalty** | `loyalty_accounts`, `loyalty_transactions` | `loyalty_accounts` stores monotonic `total_earned` and `total_burned` (`>= 0`). `loyalty_transactions` records each delta with `UNIQUE (event_log_id)`. |
| **Read Model & Recovery** | `store_day_totals`, `financial_snapshots`, `financial_snapshot_entries` | `store_day_totals` aggregates daily sales, returns, voids, and net sales. Snapshots store `snapshot_hash` (SHA-256), `max_event_log_id`, and point-in-time entry copies. |

---

## 4. How Data Consistency Is Kept

1. **Idempotent, Atomic Batch Ingestion:** `POST /events/batch` validates every event in memory before opening a transaction. Inserts use `ON CONFLICT (store_id, terminal_id, event_id) DO NOTHING RETURNING event_log_id`, creating `event_processing` rows only for newly inserted events. Any validation or `ForeignKeyViolation` error rolls back the entire batch.
2. **Deadlock-Free Concurrency Control:** `process_pending_events` claims batches of `PENDING` rows ordered by `(e.store_id, e.event_log_id)` using `FOR UPDATE OF p SKIP LOCKED`. Inside `process_event`, referenced `stores` rows are locked in ascending `store_id` order (`FOR UPDATE`) before locking `event_processing` and `event_log` (`FOR UPDATE OF p, e`). This prevents deadlocks with concurrent processors and `close-day` (which also locks `stores FOR UPDATE`).
3. **Out-of-Order Event Resolution:** If a `RETURN` or `VOID` arrives before its referenced `SALE`, it is marked `PARKED`. When the `SALE` is later processed, `process_event` queries `PARKED` dependents ordered by `(occurred_at, event_log_id)` and processes them in the same transaction, verifying `amount_minor <= sale_amount - already_reversed`.
4. **Immutable Closed Days:** `get_booking_date` checks `store_day_closures`. If `original_business_date` is already closed, the entry is booked to the earliest subsequent open date (`generate_series` up to 3,650 days) with `is_adjustment = TRUE` and `original_business_date` preserved.
5. **Gift-Card Overspend Protection:** Redemptions lock `gift_cards` and `gift_card_store_limits` (`FOR UPDATE`), verify total unredeemed allocations do not exceed `balance_minor + offline_hard_limit_minor`, and enforce:
   - `OFFLINE`: `redeemed_minor + amount_minor <= allocated_limit_minor`
   - `ONLINE`: `amount_minor <= max(0, balance_minor - remaining_allocations)`
6. **Order-Independent Loyalty Convergence:** `loyalty_accounts` maintains separate `total_earned` and `total_burned` counters (`balance = total_earned - total_burned`). Because addition is commutative, concurrent or out-of-order earn/burn events converge to the exact same balance (temporarily allowing negative balances).
7. **Deterministic Read Models & Snapshots:** `rebuild_all_read_models` reconstructs `financial_entries` and `store_day_totals` and hashes the canonically sorted JSON output with SHA-256. `create_snapshot` and `restore_snapshot` run under `REPEATABLE READ`, verify `snapshot_hash` before restoring, and replay any `APPLIED` events missing from the snapshot.

---

## 5. Failure Modes & Handling

| Failure Scenario | Handling Mechanism |
|---|---|
| **Lost ACKs / Duplicate Retries** | `unique_source_event` + `ON CONFLICT DO NOTHING` deduplicates retries; API returns `inserted` vs. `duplicates` counts. |
| **Partial / Malformed Batch** | Upfront payload validation (`400`) and single-transaction rollback (`500`) guarantee zero partial batch commits. |
| **Missing Parent Sale / Over-Refund** | Missing `SALE` parks the event (`PARKED`); non-sale reference or `amount_minor > remaining_amount` marks it `REJECTED` with `error_message`. |
| **Concurrent Day Close vs. Processing** | Both lock `stores` row `FOR UPDATE`; late arrivals after close become adjustments on the next open date; duplicate close returns `409`. |
| **Snapshot Corruption / Drift** | `restore_snapshot` recomputes SHA-256 `snapshot_hash` and aborts if it mismatches; `rebuild_and_verify` checks pre/post hashes. |
| **Database Unavailability** | `/health` returns `503`; write endpoints roll back cleanly so terminals can buffer and retry safely. |

---

## 6. Intentional Omissions

- **Authentication, Authorization & Rate Limiting:** Assumed to be enforced at an upstream API gateway; omitted to focus on ledger correctness.
- **Async Background Worker / Message Broker:** Event processing is triggered explicitly via `POST /events/process` rather than a separate worker queue (e.g., Celery/Kafka), keeping `docker compose up` minimal (`web` + `postgres`).
- **Multi-Currency FX Normalization:** `currency` is stored per event (default `INR`), but `store_day_totals` aggregates `amount_minor` directly without currency conversion.
- **Decentralized CRDTs & Online Snapshot Restore:** Loyalty uses centralized counters rather than terminal-side CRDTs; `restore_snapshot` requires event processing to be paused to avoid concurrent writer conflicts.
- **Full Rule Replay on Read-Model Rebuild:** `rebuild_financial_entries` uses persisted `event_processing.business_date` and `processing_status = 'APPLIED'` rather than re-evaluating historical day-closure state from raw events.
