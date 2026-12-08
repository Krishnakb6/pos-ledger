
from flask import Blueprint, request, jsonify
from datetime import date
from app.db import get_db_connection

day_close_bp = Blueprint("day_close", __name__)


@day_close_bp.route("/stores/<int:store_id>/close-day", methods=["POST"])
def close_day(store_id):
    data = request.get_json(silent=True) or {}
    business_date = data.get("business_date")

    if not isinstance(business_date, str):
        return jsonify({"error": "business_date is required"}), 400

    try:
        business_date = date.fromisoformat(business_date)
    except ValueError:
        return jsonify({
            "error": "Invalid date format. Use YYYY-MM-DD"
        }), 400

    connection = get_db_connection()

    try:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT store_id
                FROM stores
                WHERE store_id = %s
                FOR UPDATE
                """,
                (store_id,)
            )

            if cursor.fetchone() is None:
                connection.rollback()
                return jsonify({"error": "Store not found"}), 404

            cursor.execute(
                """
                SELECT 1
                FROM store_day_closures
                WHERE store_id = %s
                  AND business_date = %s
                """,
                (store_id, business_date)
            )

            if cursor.fetchone():
                connection.rollback()
                return jsonify({
                    "error": "Business day is already closed"
                }), 409

            cursor.execute(
                """
                SELECT
                    COALESCE(SUM(
                        CASE WHEN entry_type = 'SALE'
                        THEN amount_minor ELSE 0 END
                    ), 0) AS total_sales,

                    COALESCE(SUM(
                        CASE WHEN entry_type = 'RETURN'
                        THEN -amount_minor ELSE 0 END
                    ), 0) AS total_returns,

                    COALESCE(SUM(
                        CASE WHEN entry_type = 'VOID'
                        THEN -amount_minor ELSE 0 END
                    ), 0) AS total_voids,

                    COALESCE(SUM(amount_minor), 0) AS net_sales,

                    COUNT(*) AS entry_count

                FROM financial_entries
                WHERE store_id = %s
                  AND business_date = %s
                """,
                (store_id, business_date)
            )

            totals = cursor.fetchone()

            cursor.execute(
                """
                INSERT INTO store_day_closures (
                    store_id,
                    business_date
                )
                VALUES (%s, %s)
                """,
                (store_id, business_date)
            )

        connection.commit()

        return jsonify({
            "message": "Business day closed successfully",
            "store_id": store_id,
            "business_date": business_date.isoformat(),
            "total_sales_minor": totals[0],
            "total_returns_minor": totals[1],
            "total_voids_minor": totals[2],
            "net_sales_minor": totals[3],
            "entry_count": totals[4]
        }), 200

    except Exception as error:
        connection.rollback()
        return jsonify({"error": str(error)}), 500

    finally:
        connection.close()
