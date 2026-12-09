import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.read_model import rebuild_and_verify


result = rebuild_and_verify()

print("Hash before rebuild:", result["before_hash"])
print("Hash returned by rebuild:", result["rebuild_hash"])
print("Hash after rebuild:", result["after_hash"])

print(
    "Financial entries rebuilt:",
    result["financial_entries_rebuilt"]
)

print(
    "Store-day totals rebuilt:",
    result["store_day_totals_rebuilt"]
)

if result["passed"]:
    print("PASS: Full financial ledger and read-model rebuild is deterministic")
else:
    print("FAIL: Rebuilt read-model hash does not match")
    raise SystemExit(1)