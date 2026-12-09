# POS Ledger – Offline-First Point-of-Sale Event Processing System

An offline-first POS ledger designed to process distributed store transactions reliably, handle delayed and duplicate events, protect gift-card balances, and maintain consistent financial records across multiple stores.

## 1. Problem Overview

Retail POS systems must continue operating even when network connectivity is unavailable. Transactions generated during offline periods may reach the central system late, arrive out of order, or be delivered multiple times.

This project implements an event-driven POS ledger that addresses these challenges through:

- Idempotent event ingestion.
- Reliable processing of delayed and out-of-order events.
- Duplicate transaction protection.
- Offline gift-card redemption limits.
- Cross-store loyalty balance aggregation.
- Immutable business-day closures with adjustment entries.
- Rebuildable financial reporting read models.
- Snapshot creation and restoration.

## 2. Technology Stack

| Component | Technology |
|---|---|
| Backend API | Python, Flask |
| Database | PostgreSQL 17 |
| Database connectivity | Psycopg 3 |
| Data access | SQL |
| Testing | Pytest |
| Deployment | Docker, Docker Compose |

## 3. System Architecture

The application follows an event-driven processing architecture.

**Transaction flow:**

1. POS terminals submit transaction events through the batch ingestion API.
2. Events are stored in the central event log.
3. Duplicate events are identified using a unique source-event constraint.
4. Events are processed according to their dependencies and business rules.
5. Successfully processed financial events generate ledger entries.
6. Reporting read models aggregate financial entries into daily store totals.
7. Snapshot functionality supports recovery and read-model restoration.

**Main components:**

- Event ingestion API
- Event log
- Event processing service
- Financial ledger
- Gift-card management
- Loyalty management
- Business-day closure service
- Reporting read model
- Snapshot and restoration service

## 4. Database Design

The PostgreSQL database contains the following tables.

| Table | Purpose |
|---|---|
| stores | Store information and time zones |
| event_log | Incoming transaction events |
| event_processing | Processing status and business dates |
| store_day_closures | Closed business days |
| financial_entries | Financial ledger entries |
| gift_cards | Gift-card balances and offline limits |
| gift_card_store_limits | Store-specific redemption allocations |
| gift_card_transactions | Gift-card redemption history |
| loyalty_accounts | Aggregated loyalty balances |
| loyalty_transactions | Loyalty transaction history |
| store_day_totals | Daily reporting read model |
| financial_snapshots | Snapshot metadata and hashes |
| financial_snapshot_entries | Snapshot ledger entries |

All monetary values are represented in integer minor units to avoid floating-point precision issues.

## 5. Core Functionality

### 5.1 Idempotent Event Ingestion

The system supports the following event types:

- SALE
- RETURN
- VOID
- GIFTCARD_REDEEM
- LOYALTY_EARN
- LOYALTY_BURN

Every event is identified using its store, terminal and event identifiers.

A unique database constraint prevents duplicate deliveries from creating duplicate event records.

Batch ingestion stores event records and their processing records within a single database transaction.

### 5.2 Out-of-Order Event Processing

Events may arrive in an order different from their original occurrence.

For example, a return may arrive before its referenced sale.

The system parks unresolved return events and resolves them when the referenced sale becomes available.

This prevents incomplete transactions from being incorrectly reflected in the financial ledger.

### 5.3 Business-Day Closure

The system calculates business dates using each store's configured time zone and a two-hour business-day offset.

Once a business day is closed, late-arriving transactions are assigned to the next available open business day.

Adjustment entries retain their original business date and reference the closed reporting period.

This preserves the integrity of previously closed financial records.

### 5.4 Gift-Card Protection

Gift-card redemption uses database transactions and row-level locking to protect balances against concurrent redemption attempts.

The implementation supports:

- Online redemption against the available balance.
- Offline redemption using store-specific allocations.
- Configurable offline hard overspend limits.
- Redemption transaction history.
- Duplicate redemption protection.

The database maintains gift-card balances and store-level redemption allocations.

### 5.5 Loyalty Processing

Loyalty accounts maintain separate cumulative counters for earned and burned points.

The current balance is calculated as:

`Balance = Total Earned - Total Burned`

This makes the aggregate balance independent of the order in which earn and burn events are processed.

The implementation permits negative balances and records each loyalty transaction.

### 5.6 Rebuildable Read Models

The financial ledger acts as the source for the daily reporting read model.

The rebuild process:

1. Reconstructs financial entries from applied events and persisted processing outcomes.
2. Recalculates daily store totals.
3. Generates a canonical representation of the reporting data.
4. Computes a SHA-256 hash to verify deterministic results.

### 5.7 Snapshot and Restoration

The system supports:

- Financial snapshot creation.
- Snapshot integrity verification.
- Snapshot restoration.
- Reapplication of currently applied financial events missing from a snapshot.
- Read-model reconstruction after restoration.

Snapshot restoration should be performed with event processing paused to avoid conflicts with concurrent writers.

## 6. API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| GET | `/health` | Application and database health |
| POST | `/events/batch` | Ingest a batch of events |
| POST | `/events/process` | Process pending events |
| POST | `/stores/{store_id}/close-day` | Close a business day |
| GET | `/stores/{store_id}/daily-totals` | Retrieve daily financial totals |

### Example: Batch Event Ingestion

`POST /events/batch`

Example request:

```json
{
  "events": [
    {
      "event_id": "SALE_001",
      "store_id": 1,
      "terminal_id": "TERM_001",
      "event_type": "SALE",
      "amount_minor": 15000,
      "currency": "INR",
      "occurred_at": "2026-12-09T10:00:00+05:30"
    }
  ]
}
```

Example response:

```json
{
  "status": "success",
  "received": 1,
  "inserted": 1,
  "duplicates": 0
}
```

### Example: Process Pending Events

`POST /events/process`

Request:

```json
{
  "limit": 1000
}
```

### Example: Daily Reporting

`GET /stores/1/daily-totals`

Optional query parameters:

- `start_date`
- `end_date`

## 7. Project Setup

### Prerequisites

- Python 3.13
- PostgreSQL 17
- Docker Desktop
- Docker Compose

### Local Setup

Clone the repository:

```bash
git clone <your-repository-url>
cd pos-ledger
```

Create and activate a virtual environment:

```bash
python -m venv venv
```

Windows PowerShell:

```powershell
.\venv\Scripts\Activate.ps1
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Configure the `.env` file:

```env
DB_HOST=localhost
DB_PORT=5432
DB_NAME=pos_ledger
DB_USER=your_database_user
DB_PASSWORD=your_database_password
```

Apply the SQL files in the following order:

1. `schema.sql`
2. `002_financial_entries.sql`
3. `003_day_close.sql`
4. `004_gift_cards.sql`
5. `005_loyalty.sql`
6. `006_read_model.sql`
7. `indexes.sql`
8. `seed.sql`

Start the Flask application:

```bash
python run.py
```

The API runs at:

`http://localhost:5000`

### Docker Deployment

Build and start the application:

```bash
docker compose up --build -d
```

Check running containers:

```bash
docker compose ps
```

Check application health:

```bash
curl http://localhost:5000/health
```

View application logs:

```bash
docker compose logs -f web
```

Stop the application:

```bash
docker compose down
```

PostgreSQL data is persisted using a Docker volume.

**Note:** PostgreSQL initialization scripts execute automatically only when the data directory is first initialized. Existing database volumes require migrations to be applied separately.

## 8. Reporting Read Model

After processing financial events, rebuild the reporting read model using:

```bash
docker compose exec web python -c "from app.services.read_model import rebuild_all_read_models; print(rebuild_all_read_models())"
```

Retrieve the aggregated daily totals:

```bash
curl http://localhost:5000/stores/1/daily-totals
```


## 9. Testing

The project uses Pytest for automated testing.

Run the complete test suite:

```bash
python -m pytest -v
```

Generate a coverage report:

```bash
python -m pytest --cov=app --cov-report=term-missing
```

Automated tests cover:

- Event ingestion and duplicate detection.
- Invalid event rejection.
- Business-day closure.
- Late-event adjustments.
- Gift-card offline allocation limits.
- Duplicate gift-card redemption.
- Loyalty balance calculations.
- Cross-store loyalty processing.
- Deterministic read-model rebuilding.
- Daily totals consistency.

### Additional Validation

The project also includes separate scripts for:

- Large-scale event generation.
- Duplicate delivery simulation.
- Out-of-order event processing.
- Simulated lost acknowledgements and retries.
- Concurrent API queries.
- Concurrent ingestion and reporting queries.
- Batch atomicity checks.
- Closed-day immutability.
- Gift-card concurrency.
- Snapshot creation and restoration.

## 10. Performance and Validation Results

| Test | Observed result |
|---|---|
| Automated Pytest suite | 13 tests passed |
| Event load test | 100,000 deliveries |
| Unique events inserted | 88,000 |
| Duplicate deliveries | 12,000 |
| Event processing throughput | Approximately 72.18 events/second |
| Simulated lost acknowledgements | 20 |
| Retry validation | 1,000 unique events, 1,000 duplicate retries |
| Concurrent reporting workload | 1,500 successful queries |
| Reporting query throughput | 50 requests/second |
| Reporting p95 latency | Approximately 405 ms |
| Concurrent batch atomicity test | 20 batches, no partial states observed |

These are observed results from the development test environment, not production performance guarantees.

## 11. Design Considerations and Current Limitations

- Loyalty balances use centralized cumulative earned and burned counters. This provides order-independent aggregate results but is not a fully decentralized CRDT implementation.
- Snapshot restoration currently requires event processing to be paused.
- Snapshot restoration was tested for correctness, but it did not demonstrate a performance improvement over a full rebuild in the benchmark performed.
- Read-model reconstruction uses persisted processing outcomes and business dates rather than independently replaying every business rule from raw events.


## 12. Repository Structure

```text
pos-ledger/
│
├── app/
│   ├── routes/
│   │   ├── day_close.py
│   │   ├── events.py
│   │   ├── processing.py
│   │   └── reports.py
│   │
│   ├── services/
│   │   ├── event_processor.py
│   │   └── read_model.py
│   │
│   ├── config.py
│   ├── db.py
│   └── __init__.py
│
├── database/
│   ├── init/
│   ├── schema.sql
│   ├── seed