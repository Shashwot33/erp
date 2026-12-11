from datetime import timedelta
from pathlib import Path

import environ  # type: ignore[import-untyped]
from celery.schedules import crontab
from corsheaders.defaults import default_headers

BASE_DIR = Path(__file__).resolve().parents[2]
env = environ.Env()
environ.Env.read_env(BASE_DIR.parent / ".env")

SECRET_KEY = env("DJANGO_SECRET_KEY", default="")
DEBUG = False
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS", default=["localhost", "127.0.0.1"])
CORS_ALLOWED_ORIGINS = env.list("DJANGO_CORS_ALLOWED_ORIGINS", default=["http://localhost:5173"])

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.staticfiles",
    "corsheaders",
    "rest_framework",
    "drf_spectacular",
    "kernel.accounts",
    "kernel.tenancy",
    "kernel.rbac",
    "kernel.audit",
    "kernel.events",
    "kernel.people",
    "kernel.settings",
    "kernel.files",
    "kernel.i18n",
    "shared.finance",
    "shared.hr",
    "shared.inventory",
    "shared.notify",
    "shared.workflow",
    "shared.reports",
    "packs.school",
    "packs.school.academics",
    "packs.school.admissions",
    "packs.school.students",
    "packs.school.attendance",
    "packs.school.fees",
    "packs.school.exams",
    "packs.school.notices",
    "packs.school.homework",
    "packs.school.wallet",
    "packs.school.shop",
    "packs.school.transport",
    "packs.school.cctv",
    "packs.school.gate",
    "packs.school.portal",
    "packs.school.pilot",
    "packs.school.identity",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "kernel.tenancy.middleware.TenantMiddleware",
    "config.observability.SecurityHeaders",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "APP_DIRS": True,
        "OPTIONS": {"context_processors": ["django.template.context_processors.request"]},
    }
]
DATABASES = {
    "default": env.db(
        default="postgresql://sansar:sansar@127.0.0.1:5432/sansar",
    )
}
DATABASES["default"].setdefault("OPTIONS", {}).setdefault("connect_timeout", 2)
if runtime_role := env("DJANGO_DB_RUNTIME_ROLE", default=""):
    DATABASES["default"]["OPTIONS"]["assume_role"] = runtime_role
AUTH_USER_MODEL = "accounts.User"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 12},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
TENANT_BASE_DOMAIN = env("TENANT_BASE_DOMAIN", default="").strip(".").lower()
TENANT_HEADER_ENABLED = False
DEV_ROLE_SWITCH = env.bool("DEV_ROLE_SWITCH", default=False)
DEMO_ROLE_SWITCHER = env.bool("DEMO_ROLE_SWITCHER", default=False)
DEV_ROLE_HOSTS = env.list("DEV_ROLE_HOSTS", default=["localhost", "127.0.0.1", "[::1]"])
AUTH_FAKE_SMS_ENABLED = False
SCHOOL_FAKE_GATEWAY_ENABLED = False
WALLET_CREDIT_GATEWAYS = env.json("WALLET_CREDIT_GATEWAYS", default={})
SCHOOL_MAILBOX_FAKE_ENABLED = False
ONBOARDING_CONTROL_TENANT = env("ONBOARDING_CONTROL_TENANT", default="")
BACKUP_DATABASE_URL = env("BACKUP_DATABASE_URL", default="")
RESTORE_DATABASE_URL = env("RESTORE_DATABASE_URL", default="")
BACKUP_DIR = env("BACKUP_DIR", default="/backups")
METRICS_TOKEN = env("METRICS_TOKEN", default="")
ENABLE_INTERACTIVE_DOCS = True
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"request_console": {"class": "logging.StreamHandler"}},
    "loggers": {
        "shikshaos.requests": {
            "handlers": ["request_console"],
            "level": "INFO",
            "propagate": False,
        },
    },
}
WEB_PUSH_HOSTS = env.list(
    "WEB_PUSH_HOSTS",
    default=["fcm.googleapis.com", "updates.push.services.mozilla.com", "web.push.apple.com"],
)
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": env("REDIS_URL", default="redis://127.0.0.1:6379/0"),
        "OPTIONS": {"socket_connect_timeout": 2, "socket_timeout": 2},
    }
}
CELERY_BROKER_URL = env("CELERY_BROKER_URL", default="redis://127.0.0.1:6379/1")
CELERY_RESULT_BACKEND = env("CELERY_RESULT_BACKEND", default="redis://127.0.0.1:6379/2")
CELERY_TIMEZONE = TIME_ZONE = "Asia/Kathmandu"
NOTIFY_INBOX_TYPES = {"homework": ("homework-review-shared",)}
CELERY_BEAT_SCHEDULE = {
    "wallet-credit-payment-checks": {
        "task": "packs.school.wallet.tasks.schedule_credit_payment_checks",
        "schedule": 60.0,
    },
    "event-outbox": {
        "task": "config.tasks.schedule_outbox",
        "schedule": 60.0,
    },
    "school-document-reminders": {
        "task": "packs.school.students.tasks.schedule_document_reminders",
        "schedule": crontab(hour=8, minute=15),
    },
    "school-mailbox-provisioning": {
        "task": "packs.school.identity.tasks.dispatch_school_mailboxes",
        "schedule": 60.0,
    },
    "nightly-postgres-backup": {
        "task": "packs.school.pilot.tasks.nightly_backup",
        "schedule": crontab(hour=1, minute=30),
    },
    "school-notifications": {
        "task": "packs.school.attendance.tasks.schedule_school_notifications",
        "schedule": 300.0,
    },
    "school-monthly-billing": {
        "task": "packs.school.fees.tasks.schedule_monthly_billing",
        "schedule": crontab(hour=1, minute=15),
    },
    "finance-emi-reminders": {
        "task": "shared.finance.tasks.schedule_emi_reminders",
        "schedule": crontab(hour=8, minute=0),
    },
}
USE_TZ = True
LANGUAGE_CODE = "en"
LANGUAGES = [("en", "English"), ("ne", "Nepali")]
LOCALE_PATHS = [BASE_DIR / "locale"]
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
FILE_FAKE_SCANNER_ENABLED = False
file_endpoint = env("FILE_S3_ENDPOINT", default=None)
file_storage = {
    "bucket_name": env("FILE_S3_BUCKET", default="sansar-files"),
    "access_key": env("FILE_S3_ACCESS_KEY", default=None),
    "secret_key": env("FILE_S3_SECRET_KEY", default=None),
    "region_name": env("FILE_S3_REGION", default="us-east-1"),
    "endpoint_url": file_endpoint,
    "addressing_style": "path",
    "signature_version": "s3v4",
    "file_overwrite": False,
    "querystring_expire": 180,
    "object_parameters": {"ContentDisposition": "attachment"},
}
download_storage = {
    **file_storage,
    "endpoint_url": env("FILE_S3_PUBLIC_ENDPOINT", default=file_endpoint),
}
STORAGES = {
    "default": {"BACKEND": "storages.backends.s3.S3Storage", "OPTIONS": file_storage},
    "downloads": {
        "BACKEND": "storages.backends.s3.S3Storage",
        "OPTIONS": download_storage,
    },
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
EMAIL_HOST = env("DJANGO_EMAIL_HOST", default="localhost")
EMAIL_PORT = env.int("DJANGO_EMAIL_PORT", default=25)
EMAIL_HOST_USER = env("DJANGO_EMAIL_USER", default="")
EMAIL_HOST_PASSWORD = env("DJANGO_EMAIL_PASSWORD", default="")
EMAIL_USE_TLS = env.bool("DJANGO_EMAIL_USE_TLS", default=False)
EMAIL_TIMEOUT = 5
DEFAULT_FROM_EMAIL = env("DJANGO_DEFAULT_FROM_EMAIL", default="accounts@localhost")
CORS_ALLOW_HEADERS = (*default_headers, "x-tenant")

REST_FRAMEWORK = {
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_PERMISSION_CLASSES": ["config.permissions.DenyByDefault"],
    "DEFAULT_AUTHENTICATION_CLASSES": ["kernel.accounts.authentication.TenantJWTAuthentication"],
    "DEFAULT_THROTTLE_CLASSES": ["config.throttles.ApiRateThrottle"],
    "DEFAULT_THROTTLE_RATES": {"api": env("API_RATE", default="600/min")},
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 50,
    "EXCEPTION_HANDLER": "kernel.accounts.views.handle_exception",
}
SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=5),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
}
SPECTACULAR_SETTINGS = {
    "TITLE": "Sansar ERP API",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "SERVE_PERMISSIONS": ["rest_framework.permissions.AllowAny"],
    "ENUM_NAME_OVERRIDES": {"CalendarEnum": ["AD", "BS"]},
}

TENANT_FEATURE_ROUTES = {
    **{
        code: f"/api/v1/school/{code}/"
        for code in ("attendance", "fees", "exams", "portal", "identity")
    },
    "assistant": "/api/v1/assistant/",
}
