from hashlib import sha256
from pathlib import PurePath
from uuid import UUID, uuid4

from django.core.exceptions import ValidationError
from django.core.files.storage import storages
from django.core.files.uploadedfile import UploadedFile
from django.utils.translation import gettext as _

from kernel.accounts.models import User
from kernel.audit.services import record
from kernel.files.models import FileAsset
from kernel.files.storage import scanner
from kernel.rbac.services import has_permission
from kernel.tenancy.context import tenant_id

FILE_LIMIT = 20 * 1024 * 1024
SIGNATURES = {
    "application/pdf": b"%PDF-",
    "image/png": b"\x89PNG\r\n\x1a\n",
    "image/jpeg": b"\xff\xd8\xff",
}


def upload(file: UploadedFile, owner: User) -> FileAsset:
    current_tenant = tenant_id()
    if current_tenant is None:
        raise ValidationError(_("An active tenant is required."))
    size = file.size
    if size is None or not 0 < size <= FILE_LIMIT:
        raise ValidationError(_("Upload a file between 1 byte and 20 MB."))
    header = file.read(8)
    mime = next((kind for kind, prefix in SIGNATURES.items() if header.startswith(prefix)), None)
    if mime is None:
        raise ValidationError(_("Upload a PDF, PNG, or JPEG file."))
    file.seek(0)
    digest = sha256()
    for chunk in file.chunks():
        digest.update(chunk)
    file.seek(0)
    scan_status = scanner().scan(file)
    if scan_status == FileAsset.ScanStatus.REJECTED:
        raise ValidationError(_("The file did not pass scanning."))
    file.seek(0)
    file.content_type = mime
    storage = storages["default"]
    key = storage.save(f"tenants/{current_tenant}/{uuid4()}", file)
    try:
        return FileAsset.objects.create(
            owner=owner,
            key=key,
            name=PurePath(file.name or "upload").name,
            mime=mime,
            size=size,
            checksum=digest.hexdigest(),
            scan_status=scan_status,
        )
    except Exception:
        storage.delete(key)
        raise


def signed_download(file_id: UUID, user: User) -> str:
    assets = FileAsset.objects.filter(is_void=False, scan_status=FileAsset.ScanStatus.CLEAN)
    if not has_permission(user, "files.read"):
        assets = assets.filter(owner=user)
    asset = assets.get(pk=file_id)
    record("read_sensitive", "files.fileasset", asset.pk)
    return storages["downloads"].url(asset.key)
