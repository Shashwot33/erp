from config.settings.base import *  # noqa: F403
from config.settings.base import env

DEBUG = True
SECRET_KEY = env("DJANGO_SECRET_KEY", default="unsafe-local-development-key")
TENANT_HEADER_ENABLED = True
AUTH_FAKE_SMS_ENABLED = True
