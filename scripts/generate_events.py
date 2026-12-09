
import json
import random
from pathlib import Path
from datetime import datetime, timedelta, timezone

TOTAL_DELIVERIES = 100000
DUPLICATE_RATE = 0.12
RETURN_RATE = 0.03

random.seed(42)

now = datetime.now(timezone.utc)

unique_count = int(TOTAL_DELIVERIES * (1 - DUPLICATE_RATE))
duplicate_count = TOTAL_DELIVERIES - unique_count

return_count = int(unique_count * RETURN_RATE)
sale_count = unique_count - return_count

stores = [1, 2]
terminals = ["TERM_001", "TERM_002"]

sales = []

for i in range(sale_count):
    store_id = random.choice(stores)
    terminal_id = random.choice(terminals)

    sale_time = now - timedelta(
        hours=random.uniform(2, 47)
    )

    sale = {
        "event_id": f"LOAD2_SALE_{i:06d}",
        "store_id": store_id,
        "terminal_id": terminal_id,
        "event_type": "SALE",
        "amount_minor": random.randint(1000, 100000),
        "currency": "INR",
        "occurred_at": sale_time.isoformat()
    }

    sales.append(sale)

selected_sales = random.sample(sales, return_count)

return_events = []

for i, sale in enumerate(selected_sales):
    return_time = datetime.fromisoformat(
        sale["occurred_at"]
    ) + timedelta(minutes=random.randint(5, 60))

    return_event = {
        "event_id": f"LOAD2_RETURN_{i:06d}",
        "store_id": sale["store_id"],
        "terminal_id": sale["terminal_id"],
        "event_type": "RETURN",
        "amount_minor": random.randint(1, sale["amount_minor"]),
        "currency": "INR",
        "occurred_at": return_time.isoformat(),
        "reference_store_id": sale["store_id"],
        "reference_terminal_id": sale["terminal_id"],
        "reference_event_id": sale["event_id"]
    }

    return_events.append(return_event)

return_by_sale = {
    event["reference_event_id"]: event
    for event in return_events
}

duplicate_counts = [0] * unique_count

for _ in range(duplicate_count):
    duplicate_counts[random.randrange(unique_count)] += 1

units = []

for sale in sales:
    events = []

    return_event = return_by_sale.get(sale["event_id"])

    if return_event:
        events.append(return_event)

    events.append(sale)

    unit = []

    for event in events:
        unit.append(event)

        if event["event_type"] == "SALE":
            duplicate_index = int(
                event["event_id"].split("_")[-1]
            )
        else:
            duplicate_index = sale_count + int(
                event["event_id"].split("_")[-1]
            )

        for _ in range(duplicate_counts[duplicate_index]):
            unit.append(event.copy())

    units.append(unit)

random.shuffle(units)

output_path = Path("scripts/generated_events.jsonl")

with output_path.open("w", encoding="utf-8") as file:
    for unit in units:
        for event in unit:
            file.write(json.dumps(event) + "\n")

print("EVENT GENERATION COMPLETED")
print(f"Total deliveries: {TOTAL_DELIVERIES}")
print(f"Unique events: {unique_count}")
print(f"Duplicate deliveries: {duplicate_count}")
print(f"Sales: {sale_count}")
print(f"Returns: {return_count}")
print(f"Output: {output_path}")
