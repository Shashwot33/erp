from datetime import datetime, time, timedelta

import pytest
from django.core.mail import EmailMessage
from django.test import override_settings
from django.utils import timezone
from kernel.people.services import add_contact, create_person
from kernel.tenancy.context import tenant_scope
from kernel.tenancy.models import FeatureFlag, Tenant, TenantSetting
from packs.school.fees.models import FeeBill
from packs.school.fees.reminders import SETTING, queue_fee_email
from packs.school.fees.services import (
    FeePrice,
    assign_structure,
    configure_structure,
    generate_fees,
    prepare_run,
)
from packs.school.students.services import link_guardian, register_student
from shared.notify.models import Channel, Message, Template
from shared.notify.services import deliver, set_delivery_preferences
from test_finance import setup_finance
from test_kernel import add_member
from test_school_sis import setup_school


@pytest.mark.django_db
@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
def test_fee_email_is_windowed_idempotent_and_obeys_guardian_preference(
    mailoutbox: list[EmailMessage],
) -> None:
    school = Tenant.objects.create(slug="fee-email-school", name="School")
    other = Tenant.objects.create(slug="fee-email-other", name="Other School")
    member = add_member(school, "fee-email-parent@example.test", role="parent")
    with tenant_scope(school.pk):
        _, year, _, section = setup_school()
        finance = setup_finance()
        student = register_student(
            {"first_name": "Example", "last_name": "Learner"},
            year_id=year.pk,
            section_id=section.pk,
        )
        guardian = create_person({"first_name": "Example", "last_name": "Guardian"})
        add_contact(guardian.pk, phone="", email="fee-email-parent@example.test", whatsapp=False)
        link_guardian(student.pk, guardian.pk, member.pk, primary=True)
        structure = configure_structure(
            year_id=year.pk,
            classroom_id=section.classroom_id,
            name="Example Tuition",
            lines=[FeePrice(finance.charge.pk, 10000)],
        )
        assign_structure(
            structure_id=structure.pk, student_id=student.pk, overrides={}, scholarship=False
        )
        run = prepare_run(structure.pk, "term-1", timezone.localdate())
        generate_fees(run.pk)
        due = FeeBill.objects.get().invoice.due_on
        Template.objects.create(
            channel=Channel.EMAIL,
            language="en",
            code="example-fee",
            subject="Fee reminder",
            body="${student} due ${amount} on ${date}.",
        )
        TenantSetting.objects.create(
            key=SETTING,
            value={
                "cutoff": "09:30",
                "stop": "17:00",
                "template": "example-fee",
                "days": [-2, 0, 3],
            },
        )
        moment = datetime.combine(due - timedelta(days=2), time(10))
        assert queue_fee_email(moment) == 0
        FeatureFlag.objects.create(code=SETTING, enabled=True)
        assert queue_fee_email(moment.replace(hour=8)) == 0
        assert queue_fee_email(moment.replace(hour=17)) == 0
        assert queue_fee_email(moment - timedelta(days=1)) == 0
        assert queue_fee_email(moment) == 1
        queue_fee_email(moment)
        msg = Message.objects.get()
        assert msg.destination == "fee-email-parent@example.test"
        assert deliver(msg.pk)
        assert mailoutbox[0].subject == "Fee reminder"
        assert deliver(msg.pk)
        assert len(mailoutbox) == 1
        set_delivery_preferences(member.user_id, sms=True, email=False)
        assert queue_fee_email(datetime.combine(due, time(10))) == 0
        assert Message.objects.count() == 1
    with tenant_scope(other.pk):
        assert queue_fee_email(moment) == 0
        assert not Message.objects.exists()
