from hashlib import sha256
from typing import Any

from django.core.files.base import ContentFile
from django.core.files.storage import storages
from django.template.loader import render_to_string

from kernel.accounts.models import User
from kernel.files.models import FileAsset


def pdf_asset(
    *, owner: User, key: str, name: str, template: str, context: dict[str, Any]
) -> FileAsset:
    from weasyprint import HTML  # type: ignore[import-untyped]

    existing = FileAsset.objects.filter(key=key, is_void=False).first()
    if existing:
        return existing
    storage = storages["default"]
    if storage.exists(key):
        with storage.open(key) as stream:
            content = stream.read()
    else:
        content = HTML(string=render_to_string(template, context)).write_pdf()
        storage.save(key, ContentFile(content))
    return FileAsset.objects.create(
        owner=owner,
        key=key,
        name=name,
        mime="application/pdf",
        size=len(content),
        checksum=sha256(content).hexdigest(),
        scan_status=FileAsset.ScanStatus.CLEAN,
    )
