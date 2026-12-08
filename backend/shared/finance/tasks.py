from uuid import UUID

from celery import shared_task
from kernel.accounts.models import Membership
from kernel.tenancy.context import tenant_scope

from shared.finance.documents import render_document


@shared_task  # type: ignore[untyped-decorator]
def generate_finance_pdf(tenant: str, actor: str, kind: str, record_id: str, language: str) -> str:
    with tenant_scope(UUID(tenant)) as active:
        member = Membership.objects.select_related("user").get(user_id=actor, is_void=False)
        active.actor_id = member.user_id
        return str(render_document(kind, UUID(record_id), language, member.user).pk)
