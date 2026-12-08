from celery import shared_task


@shared_task  # type: ignore[untyped-decorator]
def ping() -> str:
    return "pong"
