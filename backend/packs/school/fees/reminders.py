from datetime import datetime, time, timedelta
from uuid import UUID

from kernel.accounts.models import Membership
from kernel.people.models import PersonContact
from kernel.tenancy.models import FeatureFlag, TenantSetting
from shared.finance.models import Invoice
from shared.finance.services import invoice_paid
from shared.notify.models import Channel, Template
from shared.notify.selectors import delivery_preferences
from shared.notify.services import enqueue

from packs.school.fees.models import FeeBill
from packs.school.students.models import GuardianLink

SETTING = "school-fee-email"


def guardian_email(student_id: UUID) -> tuple[str, UUID] | None:
    link = (
        GuardianLink.objects.filter(
            student_id=student_id,
            is_primary=True,
            is_void=False,
            relation__is_void=False,
            relation__person__is_void=False,
            account__is_active=True,
        )
        .select_related("relation")
        .first()
    )
    if link is None or link.account_id is None:
        return None
    if not Membership.objects.filter(user_id=link.account_id, is_void=False).exists():
        return None
    email = (
        PersonContact.objects.filter(person_id=link.relation.person_id, is_void=False)
        .exclude(email="")
        .order_by("created_at", "pk")
        .values_list("email", flat=True)
        .first()
    )
    return (email, link.account_id) if email else None


def queue_fee_email(now: datetime) -> int:
    if not FeatureFlag.objects.filter(code=SETTING, enabled=True, is_void=False).exists():
        return 0
    row = TenantSetting.objects.filter(key=SETTING, is_void=False).first()
    if row is None or not isinstance(row.value, dict):
        return 0
    config = row.value
    cutoff, stop = config.get("cutoff"), config.get("stop")
    offsets = config.get("days", [0])
    template_code, language = config.get("template"), config.get("language", "en")
    if (
        not isinstance(cutoff, str)
        or not isinstance(stop, str)
        or not isinstance(template_code, str)
        or language not in ("en", "ne")
        or not isinstance(offsets, list)
        or not 1 <= len(offsets) <= 12
        or any(type(offset) is not int or not -30 <= offset <= 60 for offset in offsets)
    ):
        return 0
    try:
        start_time, stop_time = time.fromisoformat(cutoff), time.fromisoformat(stop)
    except ValueError:
        return 0
    if start_time.tzinfo or stop_time.tzinfo or not start_time <= now.time() < stop_time:
        return 0
    template = Template.objects.filter(
        code=template_code, channel=Channel.EMAIL, language=language, is_void=False
    ).first()
    if template is None:
        return 0
    due_dates = {now.date() - timedelta(days=offset) for offset in offsets}
    bills = FeeBill.objects.filter(
        invoice__due_on__in=due_dates,
        invoice__status__in=[Invoice.Status.ISSUED, Invoice.Status.PARTIAL],
        invoice__is_void=False,
        is_void=False,
        assignment__student__is_void=False,
    ).select_related("invoice", "assignment__student__person")
    count = 0
    for bill in bills:
        student = bill.assignment.student
        contact = guardian_email(student.pk)
        amount = bill.invoice.total - invoice_paid(bill.invoice)
        if contact is None or amount <= 0:
            continue
        address, user = contact
        if not delivery_preferences(user)["email"]:
            continue
        enqueue(
            template,
            key=f"fee-email:{bill.invoice_id}:{user}:{now.date()}",
            destination=address,
            user_id=user,
            values={
                "student": student.person.first_name,
                "date": bill.invoice.due_on.isoformat(),
                "amount": str(amount),
            },
        )
        count += 1
    return count
