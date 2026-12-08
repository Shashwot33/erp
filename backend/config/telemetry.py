from sentry_sdk.types import Event, Hint


def sentry_event(event: Event, hint: Hint) -> Event:
    event.pop("request", None)
    event.pop("user", None)
    event.pop("extra", None)
    event.pop("breadcrumbs", None)
    return event
