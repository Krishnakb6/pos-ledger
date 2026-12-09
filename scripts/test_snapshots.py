import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db import get_db_connection
from app.services.read_model import (
    calculate_read_model_hash,
    rebuild_store_day_totals,
    restore_snapshot
)


snapshot_id = 2

with get_db_connection() as connection:
    with connection.cursor() as cursor:
        rebuild_store_day_totals(cursor)
        expected_hash = calculate_read_model_hash(cursor)

result = restore_snapshot(snapshot_id)

with get_db_connection() as connection:
    with connection.cursor() as cursor:
        restored_hash = calculate_read_model_hash(cursor)

print("Expected hash:", expected_hash)
print("Restored hash:", restored_hash)
print("Restored entries:", result["restored_entries"])
print("Replayed entries:", result["replayed_entries"])
print("Total entries:", result["total_entries"])

if (
    expected_hash == restored_hash
    and result["replayed_entries"] >= 1
):
    print("PASS: Snapshot restored and incremental replay succeeded")
else:
    print("FAIL: Snapshot replay verification failed")
    raise SystemExit(1)