from uuid import UUID

from celery import shared_task
from django.db.models import Q
from django.utils import timezone
from kernel.tenancy.context import tenant_scope
from kernel.tenancy.models import Tenant

from packs.school.identity.models import Mailbox
from packs.school.identity.services import process


@shared_task(autoretry_for=(OSError,), retry_backoff=True, max_retries=3)  # type: ignore[untyped-decorator]
def provision_school_mailboxes(tenant: str) -> None:
    with tenant_scope(UUID(tenant)):
        items = list(
            Mailbox.objects.filter(
                Q(process_after__isnull=True) | Q(process_after__lte=timezone.now()),
                status=Mailbox.Status.PENDING,
                is_void=False,
            )
            .order_by("created_at")
            .values_list("pk", flat=True)[:50]
        )
    for item in items:
        with tenant_scope(UUID(tenant)):
            process(item)
    with tenant_scope(UUID(tenant)):
        stale = Mailbox.objects.select_for_update().filter(
            credential_expires_at__lte=timezone.now(), is_void=False
        )[:50]
        for mailbox in stale:
            mailbox.credential_envelope = ""
            mailbox.credential_expires_at = None
            mailbox.save()


@shared_task  # type: ignore[untyped-decorator]
def dispatch_school_mailboxes() -> None:
    for key in (
        Tenant.objects.filter(status=Tenant.Status.ACTIVE).values_list("pk", flat=True).iterator()
    ):
        provision_school_mailboxes.delay(str(key))
