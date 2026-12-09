
from datetime import date
from flask import Blueprint, jsonify, request

from app.db import get_db_connection

reports_bp = Blueprint("reports", __name__)


@reports_bp.route(
    "/stores/<int:store_id>/daily-totals",
    methods=["GET"]
)
def get_daily_totals(store_id):
    start_date = request.args.get("start_date")
    end_date = request.args.get("end_date")

    try:
        if start_date:
            start_date = date.fromisoformat(start_date)

        if end_date:
            end_date = date.fromisoformat(end_date)

        if start_date and end_date and start_date > end_date:
            return jsonify({
                "status": "error",
                "message": "start_date cannot be after end_date"
            }), 400

        with get_db_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute("""
                    SELECT
                        store_id,
                        business_date,
                        total_sales_minor,
                        total_returns_minor,
                        total_voids_minor,
                        net_sales_minor,
                        entry_count
                    FROM store_day_totals
                    WHERE store_id = %s
                      AND (
                          %s::DATE IS NULL
                          OR business_date >= %s::DATE
                      )
                      AND (
                          %s::DATE IS NULL
                          OR business_date <= %s::DATE
                      )
                    ORDER BY business_date
                """, (
                    store_id,
                    start_date,
                    start_date,
                    end_date,
                    end_date
                ))

                rows = cursor.fetchall()

        return jsonify({
            "status": "success",
            "store_id": store_id,
            "count": len(rows),
            "data": [
                {
                    "store_id": row[0],
                    "business_date": row[1].isoformat(),
                    "total_sales_minor": row[2],
                    "total_returns_minor": row[3],
                    "total_voids_minor": row[4],
                    "net_sales_minor": row[5],
                    "entry_count": row[6]
                }
                for row in rows
            ]
        }), 200

    except ValueError:
        return jsonify({
            "status": "error",
            "message": "Dates must use YYYY-MM-DD format"
        }), 400
