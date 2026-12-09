import requests
import time

BASE_URL = "http://127.0.0.1:5000"

while True:
    response = requests.post(
        f"{BASE_URL}/events/process",
        json={"limit": 1000},
        timeout=120
    )

    response.raise_for_status()
    result = response.json()

    print(result)

    if result.get("processed", 0) == 0:
        break

    time.sleep(1)

print("Pending queue processing completed")