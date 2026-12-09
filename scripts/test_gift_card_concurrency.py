from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from app.db import get_db_connection
from app.services.event_processor import process_event


event_names = [
    "GC_CONCURRENT_001",
    "GC_CONCURRENT_002"
]

with get_db_connection() as connection:
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT event_id, event_log_id
            FROM event_log
            WHERE event_id = ANY(%s)
            """,
            (event_names,)
        )

        event_ids = dict(cursor.fetchall())

if len(event_ids) != 2:
    raise ValueError("Both test events must exist in event_log")

barrier = Barrier(2)


def process_one(event_name):
    barrier.wait()

    with get_db_connection() as connection:
        with connection.cursor() as cursor:
            return process_event(
                cursor,
                event_ids[event_name]
            )


with ThreadPoolExecutor(max_workers=2) as executor:
    futures = [
        executor.submit(process_one, event_name)
        for event_name in event_names
    ]

    results = [future.result() for future in futures]

print("Concurrent processing results:", results)
