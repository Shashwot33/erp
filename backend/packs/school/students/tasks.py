from uuid import UUID

from celery import shared_task
from django.utils import timezone
from kernel.accounts.models import Membership
from kernel.tenancy.context import tenant_scope
from kernel.tenancy.models import Tenant

from packs.school.students.document_reminders import enqueue_document_reminders
from packs.school.students.documents import transfer_certificate


@shared_task  # type: ignore[untyped-decorator]
def generate_transfer_pdf(tenant: str, actor: str, student: str, reason: str) -> str:
    with tenant_scope(UUID(tenant)) as active:
        owner = Membership.objects.select_related("user").get(user_id=actor, is_void=False).user
        active.actor_id = owner.pk
        return str(transfer_certificate(UUID(student), owner, reason).pk)


@shared_task  # type: ignore[untyped-decorator]
def remind_documents_for_tenant(tenant: str) -> None:
    with tenant_scope(UUID(tenant)):
        enqueue_document_reminders(timezone.localdate())


@shared_task  # type: ignore[untyped-decorator]
def schedule_document_reminders() -> None:
    for key in (
        Tenant.objects.filter(status=Tenant.Status.ACTIVE).values_list("pk", flat=True).iterator()
    ):
        remind_documents_for_tenant.delay(str(key))
