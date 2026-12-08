from time import sleep
from typing import Any

from botocore.exceptions import ClientError, EndpointConnectionError  # type: ignore[import-untyped]
from django.conf import settings
from django.core.files.storage import storages
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Create the private MinIO bucket for local development."

    def handle(self, *args: Any, **options: Any) -> None:
        if not settings.DEBUG:
            raise CommandError("Provision production object storage separately.")
        storage: Any = storages["default"]
        if storage.endpoint_url != "http://minio:9000":
            return
        client = storage.connection.meta.client
        for attempt in range(15):
            try:
                client.head_bucket(Bucket=storage.bucket_name)
                return
            except ClientError as exc:
                if exc.response["Error"]["Code"] != "404":
                    raise
                client.create_bucket(Bucket=storage.bucket_name)
                return
            except EndpointConnectionError:
                if attempt == 14:
                    raise
                sleep(1)
