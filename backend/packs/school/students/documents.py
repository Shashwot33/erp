from datetime import date, timedelta
from hashlib import sha256
from uuid import UUID

from django.db import transaction
from django.db.models import QuerySet
from django.utils import timezone
from kernel.accounts.models import User
from kernel.files.models import FileAsset
from kernel.files.pdf import pdf_asset
from kernel.rbac.services import has_permission
from kernel.tenancy.context import tenant_id

from packs.school.students.models import StudentDocument, StudentProfile, TransferCertificate


def certificate_key(student_id: UUID, reason: str) -> str:
    fingerprint = sha256(reason.encode()).hexdigest()[:16]
    return f"tenants/{tenant_id()}/school/certificates/{student_id}/{fingerprint}.pdf"


@transaction.atomic
def transfer_certificate(student_id: UUID, owner: User, reason: str) -> TransferCertificate:
    profile = (
        StudentProfile.objects.select_for_update()
        .select_related("person")
        .get(pk=student_id, is_void=False)
    )
    key = certificate_key(student_id, reason)
    existing = TransferCertificate.objects.filter(file__key=key, is_void=False).first()
    if existing:
        return existing
    today = timezone.localdate()
    asset = pdf_asset(
        owner=owner,
        key=key,
        name=f"{profile.number}.pdf",
        template="students/transfer.html",
        context={"student": profile, "reason": reason, "issued_on": today},
    )
    return TransferCertificate.objects.create(
        student=profile, reason=reason, file=asset, issued_on=today
    )


@transaction.atomic
def attach_document(
    owner: User,
    student_id: UUID,
    *,
    file_id: UUID,
    title: str,
    kind: str,
    expires_on: date | None,
) -> StudentDocument:
    student = StudentProfile.objects.select_for_update().get(pk=student_id, is_void=False)
    assets = FileAsset.objects.filter(
        mime="application/pdf", scan_status=FileAsset.ScanStatus.CLEAN, is_void=False
    )
    if not has_permission(owner, "files.read"):
        assets = assets.filter(owner=owner)
    asset = assets.get(pk=file_id)
    existing = StudentDocument.objects.filter(student=student, file=asset, is_void=False).first()
    if existing:
        existing.title = title
        existing.kind = kind
        existing.expires_on = expires_on
        existing.save()
        return existing
    return StudentDocument.objects.create(
        student=student, file=asset, title=title, kind=kind, expires_on=expires_on
    )


def expiring_documents(days: int) -> QuerySet[StudentDocument]:
    return (
        StudentDocument.objects.filter(
            expires_on__lte=timezone.localdate() + timedelta(days=days),
            is_void=False,
            file__is_void=False,
            student__is_void=False,
        )
        .select_related("student", "student__person")
        .order_by("expires_on", "pk")
    )
