from config.settings.base import *  # noqa: F403
from config.settings.base import ALLOWED_HOSTS, download_storage, env, file_storage

DEBUG = True
SECRET_KEY = env("DJANGO_SECRET_KEY", default="unsafe-local-development-key")
ALLOWED_HOSTS = [*ALLOWED_HOSTS, "backend"]
TENANT_HEADER_ENABLED = True
AUTH_FAKE_SMS_ENABLED = True
SCHOOL_FAKE_GATEWAY_ENABLED = True
SCHOOL_MAILBOX_FAKE_ENABLED = True
FILE_FAKE_SCANNER_ENABLED = True
if file_storage["endpoint_url"] is None:
    file_storage.update(
        endpoint_url="http://minio:9000",
        access_key=env("MINIO_ROOT_USER", default="sansar-local"),
        secret_key=env("MINIO_ROOT_PASSWORD", default="sansar-local-password"),
    )
    download_storage.update(
        endpoint_url=env("FILE_S3_PUBLIC_ENDPOINT", default="http://localhost:9000"),
        access_key=file_storage["access_key"],
        secret_key=file_storage["secret_key"],
    )
