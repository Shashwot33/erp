from django.core.exceptions import ImproperlyConfigured

from config.settings.base import *  # noqa: F403
from config.settings.base import DEMO_ROLE_SWITCHER, DEV_ROLE_SWITCH, env

if DEV_ROLE_SWITCH or DEMO_ROLE_SWITCHER:
    raise ImproperlyConfigured("Demo role switching cannot be enabled in production.")

SECRET_KEY = env("DJANGO_SECRET_KEY")
if len(SECRET_KEY) < 50:
    raise ImproperlyConfigured("DJANGO_SECRET_KEY must contain at least 50 characters.")

ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS")
SECURE_SSL_REDIRECT = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = 31536000
SECURE_CONTENT_TYPE_NOSNIFF = True
ENABLE_INTERACTIVE_DOCS = False

if dsn := env("SENTRY_DSN", default=""):
    import sentry_sdk

    from config.telemetry import sentry_event

    sentry_sdk.init(
        dsn=dsn, send_default_pii=False, include_local_variables=False, before_send=sentry_event
    )
