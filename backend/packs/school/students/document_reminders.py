from datetime import date, timedelta

from kernel.accounts.models import Membership
from kernel.rbac.services import has_permission
from kernel.tenancy.models import TenantSetting
from shared.notify.models import Channel, Template
from shared.notify.services import enqueue

from packs.school.students.models import StudentDocument

SETTING = "school-document-reminders"


def enqueue_document_reminders(day: date) -> None:
    config = (
        TenantSetting.objects.filter(key=SETTING, is_void=False)
        .values_list("value", flat=True)
        .first()
    )
    if not isinstance(config, dict):
        return
    template_code = config.get("template")
    offsets = config.get("days")
    if not isinstance(template_code, str) or not isinstance(offsets, list):
        return
    dates = {
        day + timedelta(days=value) for value in offsets if type(value) is int and 0 <= value <= 365
    }
    template = Template.objects.filter(
        code=template_code,
        channel=Channel.IN_APP,
        language=config.get("language", "en"),
        is_void=False,
    ).first()
    if not template or not dates:
        return
    assignments = (
        Membership.objects.filter(
            is_void=False,
            user__is_active=True,
            userrole__role__grants__has_key="school.students.manage",
            userrole__role__is_void=False,
            userrole__is_void=False,
        )
        .select_related("user")
        .distinct()
    )
    recipients = [
        member.user_id
        for member in assignments
        if has_permission(member.user, "school.students.manage")
    ]
    if not recipients:
        return
    documents = StudentDocument.objects.filter(
        expires_on__in=dates,
        is_void=False,
        student__is_void=False,
        file__is_void=False,
    ).select_related("student")
    for document in documents.iterator():
        for recipient in recipients:
            enqueue(
                template,
                key=f"doc-expiry:{document.pk}:{recipient}:{document.expires_on}:{day}",
                user_id=recipient,
                destination="",
                values={
                    "student_number": document.student.number,
                    "kind": document.kind,
                    "expires_on": str(document.expires_on),
                },
            )
