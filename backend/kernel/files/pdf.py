from hashlib import sha256
from typing import Any

from django.core.files.base import ContentFile
from django.core.files.storage import storages
from django.template.loader import render_to_string

from kernel.accounts.models import User
from kernel.files.models import FileAsset


def render_pdf(template: str, context: dict[str, Any]) -> bytes:
    from weasyprint import HTML  # type: ignore[import-untyped]

    content: bytes = HTML(string=render_to_string(template, context)).write_pdf()
    return content


def pdf_asset(
    *, owner: User, key: str, name: str, template: str, context: dict[str, Any]
) -> FileAsset:
    existing = FileAsset.objects.filter(key=key, is_void=False).first()
    if existing:
        return existing
    storage = storages["default"]
    if storage.exists(key):
        with storage.open(key) as stream:
            content = stream.read()
    else:
        content = render_pdf(template, context)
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
