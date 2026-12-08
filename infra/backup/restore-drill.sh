#!/bin/sh
set -eu

: "${BACKUP_DATABASE_URL:?Configure the source backup connection}"
: "${RESTORE_DATABASE_URL:?Configure a dedicated empty staging restore database}"

started=$(date +%s)
archive=$(python backend/manage.py backup_database)
python backend/manage.py restore_database "$archive"

python - <<'PY'
import os

from psycopg import connect


def inspect(target):
    with connect(target, connect_timeout=10) as database:
        migrations = database.execute("SELECT count(*) FROM django_migrations").fetchone()
        tenants = database.execute("SELECT count(*) FROM tenancy_tenant").fetchone()
        return migrations, tenants


source = inspect(os.environ["BACKUP_DATABASE_URL"])
restored = inspect(os.environ["RESTORE_DATABASE_URL"])
if source != restored:
    raise SystemExit(f"Restore drill count mismatch. Source {source}; restored {restored}.")
print(f"Restore drill verified {restored[0][0]} migrations and {restored[1][0]} tenants.")
PY

printf 'Archive %s verified in %s seconds.\n' "$archive" "$(($(date +%s) - started))"
