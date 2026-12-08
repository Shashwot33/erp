from hashlib import sha256
from uuid import UUID

from django.db import transaction
from django.utils import timezone
from kernel.accounts.models import User
from kernel.files.pdf import pdf_asset
from kernel.tenancy.context import tenant_id

from packs.school.students.models import StudentProfile, TransferCertificate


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
