"""Waits for PostgreSQL. Exit 0 = seeded (ops.seed_state completed), 10 = reachable but not seeded, 1 = not reachable."""
import os
import sys
import time

import psycopg

url = os.environ.get("DATABASE_URL", "").replace("+psycopg", "")
for i in range(60):
    try:
        with psycopg.connect(url, connect_timeout=3) as conn, conn.cursor() as cur:
            # Seeded only when the single seed transaction wrote its completion marker (ops.seed_state).
            cur.execute("SELECT to_regclass('ops.seed_state') IS NOT NULL")
            if not cur.fetchone()[0]:
                print("Schema not present yet: seeding.")
                sys.exit(10)
            cur.execute("SELECT status, total_rows FROM ops.seed_state WHERE id = 1")
            row = cur.fetchone()
            if row and row[0] == "completed":
                print(f"Database seeded ({row[1]} rows, ops.seed_state = completed).")
                sys.exit(0)
            print("Seed marker missing: seeding.")
            sys.exit(10)
    except Exception as e:  # database still starting
        print(f"Waiting for database ({i + 1}/60): {str(e).splitlines()[0][:100]}")
        time.sleep(1)
print("Database wait timed out.")
sys.exit(1)
