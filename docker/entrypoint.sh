#!/bin/sh
set -e

echo "=== EBuddy Web Application Initializing ==="

python -c "
import os, sys, time, psycopg

db_url = os.environ.get('DATABASE_URL', 'postgresql://ebuddy_user:ebuddy_password@db:5432/ebuddy')
if '+psycopg' in db_url:
    db_url = db_url.replace('+psycopg', '')

print('Checking PostgreSQL database connection...')
for i in range(30):
    try:
        conn = psycopg.connect(db_url, connect_timeout=3)
        with conn.cursor() as cur:
            # Use ops.seed_state completion marker, not kb.course count
            cur.execute(\"\"\"
                SELECT status FROM ops.seed_state WHERE id = 1;
            \"\"\")
            row = cur.fetchone()
            if row and row[0] == 'completed':
                print('Database already seeded (ops.seed_state = completed).')
                sys.exit(0)
            else:
                print('Database not seeded yet. Triggering seed load...')
                sys.exit(10)
    except (psycopg.errors.UndefinedTable, psycopg.errors.InvalidSchemaName):
        # ops.seed_state doesn't exist yet (init.sql hasn't run or old volume before ops.seed_state existed)
        print('Database not seeded or ops.seed_state missing. Triggering seed load...')
        sys.exit(10)
    except Exception as e:
        print(f'Waiting for database (attempt {i+1}/30)...')
        time.sleep(1)

print('Database wait timed out.')
sys.exit(1)
" || STATUS=$?

if [ "$STATUS" = "10" ]; then
    echo "Running database seed loader..."
    if ! python scripts/seed_loader.py --reset; then
        echo "[FAILED] Database seed loader failed!"
        exit 1
    fi
elif [ -n "$STATUS" ] && [ "$STATUS" != "0" ]; then
    echo "[FAILED] Database readiness check failed with status $STATUS!"
    exit 1
fi

echo "Starting Uvicorn HTTP server on 0.0.0.0:8000..."
exec uvicorn app.main:app --host 0.0.0.0 --port 8000
