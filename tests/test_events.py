
import os
import uuid
from datetime import datetime, timezone

import requests

BASE_URL = os.getenv("BASE_URL", "http://127.0.0.1:5000")


def create_event(event_id):
    return {
        "event_id": event_id,
        "store_id": 1,
        "terminal_id": "PYTEST_TERM_001",
        "event_type": "SALE",
        "amount_minor": 15000,
        "currency": "INR",
        "occurred_at": datetime.now(timezone.utc).isoformat()
    }


def test_valid_event_ingestion():
    event_id = f"PYTEST_{uuid.uuid4().hex}"

    response = requests.post(
        f"{BASE_URL}/events/batch",
        json={"events": [create_event(event_id)]},
        timeout=30
    )

    assert response.status_code == 200

    result = response.json()

    assert result["inserted"] == 1
    assert result["duplicates"] == 0


def test_duplicate_event_is_ignored():
    event_id = f"PYTEST_DUP_{uuid.uuid4().hex}"
    event = create_event(event_id)

    first_response = requests.post(
        f"{BASE_URL}/events/batch",
        json={"events": [event]},
        timeout=30
    )

    second_response = requests.post(
        f"{BASE_URL}/events/batch",
        json={"events": [event]},
        timeout=30
    )

    assert first_response.status_code == 200
    assert second_response.status_code == 200

    first_result = first_response.json()
    second_result = second_response.json()

    assert first_result["inserted"] == 1
    assert second_result["inserted"] == 0
    assert second_result["duplicates"] == 1


def test_invalid_event_is_rejected():
    event = {
        "event_id": f"PYTEST_INVALID_{uuid.uuid4().hex}",
        "store_id": 1,
        "terminal_id": "PYTEST_TERM_001",
        "event_type": "INVALID_EVENT",
        "amount_minor": 15000,
        "currency": "INR",
        "occurred_at": datetime.now(timezone.utc).isoformat()
    }

    response = requests.post(
        f"{BASE_URL}/events/batch",
        json={"events": [event]},
        timeout=30
    )

    assert response.status_code in (400, 422)
