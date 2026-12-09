from uuid import UUID

from celery import shared_task
from django.utils import timezone
from kernel.tenancy.context import tenant_scope
from kernel.tenancy.models import Tenant

from packs.school.attendance.gate_import import import_gate_arrivals
from packs.school.attendance.services import absent_alerts
from packs.school.fees.reminders import queue_fee_email
from packs.school.fees.services import send_fee_reminders


@shared_task  # type: ignore[untyped-decorator]
def school_notifications(tenant: str) -> None:
    with tenant_scope(UUID(tenant)):
        moment = timezone.localtime()
        import_gate_arrivals(moment)
        absent_alerts(moment)
        send_fee_reminders(moment)
        queue_fee_email(moment)


@shared_task  # type: ignore[untyped-decorator]
def schedule_school_notifications() -> None:
    tenants = Tenant.objects.filter(status=Tenant.Status.ACTIVE).values_list("pk", flat=True)
    for key in tenants.iterator():
        school_notifications.delay(str(key))
