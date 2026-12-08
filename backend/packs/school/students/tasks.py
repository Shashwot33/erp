from uuid import UUID

from celery import shared_task
from kernel.accounts.models import Membership
from kernel.tenancy.context import tenant_scope

from packs.school.students.documents import transfer_certificate


@shared_task  # type: ignore[untyped-decorator]
def generate_transfer_pdf(tenant: str, actor: str, student: str, reason: str) -> str:
    with tenant_scope(UUID(tenant)) as active:
        owner = Membership.objects.select_related("user").get(user_id=actor, is_void=False).user
        active.actor_id = owner.pk
        return str(transfer_certificate(UUID(student), owner, reason).pk)
