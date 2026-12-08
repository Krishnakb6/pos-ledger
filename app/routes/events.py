from datetime import datetime
from flask import Blueprint, jsonify, request
from psycopg.types.json import Jsonb
from psycopg.errors import ForeignKeyViolation
from app.db import get_db_connection

events_bp = Blueprint("events", __name__)

ALLOWED_EVENT_TYPES = {
    "SALE",
    "RETURN",
    "VOID",
    "GIFTCARD_REDEEM",
    "LOYALTY_EARN",
    "LOYALTY_BURN"
}

AMOUNT_EVENT_TYPES = {
    "SALE",
    "RETURN",
    "VOID",
    "GIFTCARD_REDEEM"
}

LOYALTY_EVENT_TYPES = {
    "LOYALTY_EARN",
    "LOYALTY_BURN"
}


def is_positive_integer(value):
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def validate_event(event, index):
    if not isinstance(event, dict):
        raise ValueError(f"Event at index {index} must be a JSON object")

    required_fields = [
        "event_id",
        "store_id",
        "terminal_id",
        "event_type",
        "occurred_at"
    ]

    for field in required_fields:
        if field not in event:
            raise ValueError(f"Event at index {index} is missing {field}")

    if not isinstance(event["event_id"], str) or not event["event_id"].strip():
        raise ValueError(f"Event at index {index} has an invalid event_id")

    if len(event["event_id"]) > 100:
        raise ValueError(f"Event at index {index}: event_id is too long")

    if not is_positive_integer(event["store_id"]):
        raise ValueError(f"Event at index {index} has an invalid store_id")

    if not isinstance(event["terminal_id"], str) or not event["terminal_id"].strip():
        raise ValueError(f"Event at index {index} has an invalid terminal_id")

    if len(event["terminal_id"]) > 100:
        raise ValueError(f"Event at index {index}: terminal_id is too long")

    event_type = event["event_type"]

    is_offline = event.get("is_offline", False)

    if not isinstance(is_offline, bool):
        raise ValueError(f"Event at index {index} has an invalid is_offline value")

    if event_type != "GIFTCARD_REDEEM" and is_offline:
        raise ValueError(f"Event at index {index}: is_offline is only valid for gift card redemptions")

    if event_type not in ALLOWED_EVENT_TYPES:
        raise ValueError(f"Event at index {index} has an unsupported event_type")

    amount_minor = event.get("amount_minor", 0)
    points = event.get("points", 0)

    if not isinstance(amount_minor, int) or isinstance(amount_minor, bool) or amount_minor < 0:
        raise ValueError(f"Event at index {index} has an invalid amount_minor")

    if not isinstance(points, int) or isinstance(points, bool) or points < 0:
        raise ValueError(f"Event at index {index} has invalid points")

    if event_type in AMOUNT_EVENT_TYPES and (amount_minor <= 0 or points != 0):
        raise ValueError(f"Event at index {index} requires a positive amount and zero points")

    if event_type in LOYALTY_EVENT_TYPES and (points <= 0 or amount_minor != 0):
        raise ValueError(f"Event at index {index} requires positive points and zero amount")

    currency = event.get("currency", "INR")

    if not isinstance(currency, str) or len(currency) != 3 or not currency.isalpha():
        raise ValueError(f"Event at index {index} has an invalid currency")

    occurred_at = event["occurred_at"]

    if not isinstance(occurred_at, str):
        raise ValueError(f"Event at index {index} has an invalid occurred_at")

    try:
        parsed_time = datetime.fromisoformat(occurred_at.replace("Z", "+00:00"))
    except ValueError:
        raise ValueError(f"Event at index {index} has an invalid occurred_at")

    if parsed_time.tzinfo is None or parsed_time.utcoffset() is None:
        raise ValueError(f"Event at index {index}: occurred_at must include a timezone")

    reference_fields = [
        "reference_store_id",
        "reference_terminal_id",
        "reference_event_id"
    ]

    if event_type in {"RETURN", "VOID"}:
        if not is_positive_integer(event.get("reference_store_id")):
            raise ValueError(f"Event at index {index} requires a valid reference_store_id")

        if not isinstance(event.get("reference_terminal_id"), str) or not event["reference_terminal_id"].strip():
            raise ValueError(f"Event at index {index} requires a reference_terminal_id")

        if not isinstance(event.get("reference_event_id"), str) or not event["reference_event_id"].strip():
            raise ValueError(f"Event at index {index} requires a reference_event_id")
    else:
        if any(field in event and event[field] is not None for field in reference_fields):
            raise ValueError(f"Event at index {index} cannot contain sale reference fields")

    if event_type == "GIFTCARD_REDEEM":
        if not isinstance(event.get("gift_card_id"), str) or not event["gift_card_id"].strip():
            raise ValueError(f"Event at index {index} requires a gift_card_id")

    if event_type in LOYALTY_EVENT_TYPES:
        if not isinstance(event.get("customer_id"), str) or not event["customer_id"].strip():
            raise ValueError(f"Event at index {index} requires a customer_id")

    payload = event.get("payload", {})

    if not isinstance(payload, dict):
        raise ValueError(f"Event at index {index}: payload must be a JSON object")

    return {
        "event_id": event["event_id"],
        "store_id": event["store_id"],
        "terminal_id": event["terminal_id"],
        "event_type": event_type,
        "amount_minor": amount_minor,
        "points": points,
        "currency": currency.upper(),
        "occurred_at": parsed_time,
        "reference_store_id": event.get("reference_store_id"),
        "reference_terminal_id": event.get("reference_terminal_id"),
        "reference_event_id": event.get("reference_event_id"),
        "gift_card_id": event.get("gift_card_id"),
        "customer_id": event.get("customer_id"),
        "payload": payload,
        "is_offline": is_offline,
    }


@events_bp.route("/events/batch", methods=["POST"])
def ingest_event_batch():
    data = request.get_json(silent=True)

    if not isinstance(data, dict) or not isinstance(data.get("events"), list):
        return jsonify({
            "status": "error",
            "message": "Request must contain an events array"
        }), 400

    raw_events = data["events"]

    if not raw_events:
        return jsonify({
            "status": "error",
            "message": "Events array cannot be empty"
        }), 400

    try:
        validated_events = [
            validate_event(event, index)
            for index, event in enumerate(raw_events)
        ]
    except ValueError as error:
        return jsonify({
            "status": "error",
            "message": str(error)
        }), 400

    inserted = 0
    duplicates = 0

    insert_query = """
        INSERT INTO event_log (
    event_id,
    store_id,
    terminal_id,
    event_type,
    amount_minor,
    points,
    currency,
    occurred_at,
    reference_store_id,
    reference_terminal_id,
    reference_event_id,
    gift_card_id,
    is_offline,
    customer_id,
    payload
)
VALUES (
    %(event_id)s,
    %(store_id)s,
    %(terminal_id)s,
    %(event_type)s,
    %(amount_minor)s,
    %(points)s,
    %(currency)s,
    %(occurred_at)s,
    %(reference_store_id)s,
    %(reference_terminal_id)s,
    %(reference_event_id)s,
    %(gift_card_id)s,
    %(is_offline)s,
    %(customer_id)s,
    %(payload)s
)
        ON CONFLICT (store_id, terminal_id, event_id)
        DO NOTHING
        RETURNING event_log_id
    """

    processing_query = """
        INSERT INTO event_processing (event_log_id)
        VALUES (%s)
    """

    try:
        with get_db_connection() as connection:
            with connection.cursor() as cursor:
                for event in validated_events:
                    event_data = event.copy()
                    event_data["payload"] = Jsonb(event["payload"])

                    cursor.execute(insert_query, event_data)
                    result = cursor.fetchone()

                    if result is None:
                        duplicates += 1
                    else:
                        event_log_id = result[0]
                        cursor.execute(processing_query, (event_log_id,))
                        inserted += 1

    except ForeignKeyViolation:
        return jsonify({
            "status": "error",
            "message": "One or more events reference a store that does not exist. No events were inserted."
        }), 400

    except Exception:
        return jsonify({
            "status": "error",
            "message": "Batch ingestion failed. No events were committed."
        }), 500

    return jsonify({
        "status": "success",
        "received": len(validated_events),
        "inserted": inserted,
        "duplicates": duplicates
    }), 200