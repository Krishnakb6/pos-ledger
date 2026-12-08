from flask import Blueprint, jsonify, request
from app.services.event_processor import process_pending_events

processing_bp = Blueprint("processing", __name__)


@processing_bp.route("/events/process", methods=["POST"])
def process_events():
    data = request.get_json(silent=True) or {}
    limit = data.get("limit", 100)

    if not isinstance(limit, int) or isinstance(limit, bool) or limit < 1 or limit > 1000:
        return jsonify({
            "status": "error",
            "message": "Limit must be an integer between 1 and 1000"
        }), 400

    try:
        results = process_pending_events(limit)

        return jsonify({
            "status": "success",
            **results
        }), 200

    except Exception:
        return jsonify({
            "status": "error",
            "message": "Event processing failed"
        }), 500