from uuid import UUID

from celery import shared_task
from django.db import OperationalError
from django.utils import timezone
from kernel.accounts.models import Membership
from kernel.tenancy.context import tenant_scope
from kernel.tenancy.models import Tenant

from shared.finance.documents import render_document
from shared.finance.services import send_emi_reminders


@shared_task  # type: ignore[untyped-decorator]
def generate_finance_pdf(tenant: str, actor: str, kind: str, record_id: str, language: str) -> str:
    with tenant_scope(UUID(tenant)) as active:
        member = Membership.objects.select_related("user").get(user_id=actor, is_void=False)
        active.actor_id = member.user_id
        return str(render_document(kind, UUID(record_id), language, member.user).pk)


@shared_task(autoretry_for=(OperationalError,), retry_backoff=True)  # type: ignore[untyped-decorator]
def tenant_emi_reminders(tenant: str) -> int:
    with tenant_scope(UUID(tenant)):
        return send_emi_reminders(timezone.localdate())


@shared_task  # type: ignore[untyped-decorator]
def schedule_emi_reminders() -> None:
    tenants = Tenant.objects.filter(status=Tenant.Status.ACTIVE).values_list("pk", flat=True)
    for key in tenants.iterator():
        tenant_emi_reminders.delay(str(key))
