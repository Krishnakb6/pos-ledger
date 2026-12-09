
import json
from pathlib import Path
from datetime import datetime, timezone

file_path = Path("scripts/generated_events.jsonl")

events = []

with file_path.open("r", encoding="utf-8") as file:
    for line in file:
        events.append(json.loads(line))

first_seen = {}
unique_events = {}
duplicate_count = 0
duplicate_mismatches = 0

for position, event in enumerate(events):
    key = (
        event["store_id"],
        event["terminal_id"],
        event["event_id"]
    )

    if key in first_seen:
        duplicate_count += 1

        if unique_events[key] != event:
            duplicate_mismatches += 1
    else:
        first_seen[key] = position
        unique_events[key] = event

sales = {
    event["event_id"]: event
    for event in unique_events.values()
    if event["event_type"] == "SALE"
}

returns = [
    event
    for event in unique_events.values()
    if event["event_type"] == "RETURN"
]

sale_count = len(sales)
return_count = len(returns)
unique_count = len(unique_events)

orphan_order_errors = 0
missing_references = 0

for event in returns:
    reference = event["reference_event_id"]

    if reference not in sales:
        missing_references += 1
        continue

    sale = sales[reference]

    return_key = (
        event["store_id"],
        event["terminal_id"],
        event["event_id"]
    )

    sale_key = (
        sale["store_id"],
        sale["terminal_id"],
        sale["event_id"]
    )

    if first_seen[return_key] >= first_seen[sale_key]:
        orphan_order_errors += 1

now = datetime.now(timezone.utc)
timestamp_errors = 0

for event in unique_events.values():
    occurred_at = datetime.fromisoformat(
        event["occurred_at"]
    )

    age_hours = (
        now - occurred_at.astimezone(timezone.utc)
    ).total_seconds() / 3600

    if age_hours < 0 or age_hours > 48:
        timestamp_errors += 1

checks = {
    "total_deliveries": len(events) == 100000,
    "unique_events": unique_count == 88000,
    "duplicate_deliveries": duplicate_count == 12000,
    "duplicate_payloads_match": duplicate_mismatches == 0,
    "sales": sale_count == 85360,
    "returns": return_count == 2640,
    "return_references": missing_references == 0,
    "returns_arrive_before_sales": orphan_order_errors == 0,
    "timestamps_within_48_hours": timestamp_errors == 0
}

print("\nWORKLOAD VALIDATION")
print("Total deliveries:", len(events))
print("Unique events:", unique_count)
print("Duplicate deliveries:", duplicate_count)
print("Sales:", sale_count)
print("Returns:", return_count)
print("Missing sale references:", missing_references)
print("Return ordering errors:", orphan_order_errors)
print("Timestamp errors:", timestamp_errors)

print("\nVALIDATION CHECKS")

for name, passed in checks.items():
    print(f"{name}: {'PASS' if passed else 'FAIL'}")

print(
    "\nOVERALL:",
    "PASS" if all(checks.values()) else "FAIL"
)
