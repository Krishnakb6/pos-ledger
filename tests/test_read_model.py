
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db import get_db_connection
from app.services.read_model import (
    get_store_day_totals_hash,
    rebuild_all_read_models
)


def test_read_model_rebuild_is_deterministic():
    rebuild_all_read_models()
    first_hash = get_store_day_totals_hash()

    rebuild_all_read_models()
    second_hash = get_store_day_totals_hash()

    assert first_hash == second_hash


def test_daily_totals_match_financial_entries():
    with get_db_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT
                    f.store_id,
                    f.business_date,
                    COALESCE(SUM(
                        CASE WHEN f.entry_type = 'SALE'
                        THEN f.amount_minor ELSE 0 END
                    ), 0) AS total_sales,
                    COALESCE(SUM(
                        CASE WHEN f.entry_type = 'RETURN'
                        THEN ABS(f.amount_minor) ELSE 0 END
                    ), 0) AS total_returns,
                    COALESCE(SUM(
                        CASE WHEN f.entry_type = 'VOID'
                        THEN ABS(f.amount_minor) ELSE 0 END
                    ), 0) AS total_voids,
                    COUNT(*) AS entry_count
                FROM financial_entries f
                GROUP BY f.store_id, f.business_date
                ORDER BY f.store_id, f.business_date
            """)

            expected_rows = cursor.fetchall()

            cursor.execute("""
                SELECT
                    store_id,
                    business_date,
                    total_sales_minor,
                    total_returns_minor,
                    total_voids_minor,
                    entry_count
                FROM store_day_totals
                ORDER BY store_id, business_date
            """)

            actual_rows = cursor.fetchall()

    assert expected_rows == actual_rows
