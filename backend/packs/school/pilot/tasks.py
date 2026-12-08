from celery import shared_task
from django.conf import settings
from django.core.cache import cache
from django.utils import timezone

from config.backup import backup_database


@shared_task  # type: ignore[untyped-decorator]
def nightly_backup() -> str | None:
    if not settings.BACKUP_DATABASE_URL:
        return None
    key = f"backup-once:{timezone.localdate().isoformat()}"
    if not cache.add(key, "running", timeout=7200):
        return None
    try:
        path = backup_database()
    except Exception:
        cache.delete(key)
        raise
    cache.set(key, "done", timeout=172800)
    return path.name
