import os
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from django.conf import settings
from django.core.management.base import CommandError
from psycopg import connect
from psycopg.conninfo import conninfo_to_dict

PG_VARS = {
    "host": "PGHOST",
    "port": "PGPORT",
    "dbname": "PGDATABASE",
    "user": "PGUSER",
    "password": "PGPASSWORD",
    "sslmode": "PGSSLMODE",
    "sslrootcert": "PGSSLROOTCERT",
}


def run_postgres(command: list[str], dsn: str) -> None:
    config = conninfo_to_dict(dsn)
    if not config.get("dbname"):
        raise CommandError("Specify an explicit PostgreSQL database.")
    child_env = {key: value for key, value in os.environ.items() if not key.startswith("PG")}
    child_env.update(
        {env: str(value) for key, env in PG_VARS.items() if (value := config.get(key)) is not None}
    )
    child_env["PGCONNECT_TIMEOUT"] = "10"
    try:
        subprocess.run(command, env=child_env, check=True, timeout=3600, stdout=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError) as exc:
        raise CommandError("PostgreSQL backup operation failed.") from exc


def backup_database() -> Path:
    if not settings.BACKUP_DATABASE_URL:
        raise CommandError("Set BACKUP_DATABASE_URL to a dedicated backup connection.")
    directory = Path(settings.BACKUP_DIR)
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    archive = directory / f"shikshaos-{stamp}-{uuid4().hex[:6]}.dump"
    fd = os.open(archive.with_suffix(".partial"), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    os.close(fd)
    partial = archive.with_suffix(".partial")
    try:
        run_postgres(
            ["pg_dump", "--format=custom", "-f", str(partial)], settings.BACKUP_DATABASE_URL
        )
        run_postgres(["pg_restore", "--list", str(partial)], settings.BACKUP_DATABASE_URL)
        partial.rename(archive)
    finally:
        partial.unlink(missing_ok=True)
    return archive


def restore_database(archive: Path, target: str) -> None:
    if not archive.is_file() or not target:
        raise CommandError("Provide an existing archive and RESTORE_DATABASE_URL.")
    expected = (
        conninfo_to_dict(settings.BACKUP_DATABASE_URL) if settings.BACKUP_DATABASE_URL else {}
    )
    candidate = conninfo_to_dict(target)
    dbname = candidate.get("dbname")
    if not dbname or dbname in {expected.get("dbname"), settings.DATABASES["default"]["NAME"]}:
        raise CommandError("Restore only into a dedicated empty database with a different name.")
    with connect(target, connect_timeout=10) as database, database.cursor() as cursor:
        cursor.execute(
            "SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace "
            "WHERE n.nspname NOT IN ('information_schema', 'pg_catalog') "
            "AND n.nspname NOT LIKE 'pg_%' AND c.relkind IN ('r', 'p', 'v', 'm', 'S') LIMIT 1"
        )
        if cursor.fetchone():
            raise CommandError("The restore database already contains application objects.")
    run_postgres(
        [
            "pg_restore",
            "--single-transaction",
            "--exit-on-error",
            "--no-owner",
            "--no-privileges",
            "-d",
            str(dbname),
            str(archive),
        ],
        target,
    )
