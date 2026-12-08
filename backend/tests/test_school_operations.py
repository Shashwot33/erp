from datetime import datetime, time, timedelta

import pytest
from django.utils import timezone
from kernel.i18n.calendars import convert_date
from kernel.people.services import add_contact, create_person
from kernel.tenancy.context import tenant_scope
from kernel.tenancy.models import Tenant, TenantSetting
from packs.school.attendance.models import AttendanceRecord
from packs.school.attendance.services import absent_alerts, mark_attendance
from packs.school.fees.models import FeeBill, FeeLine
from packs.school.fees.services import (
    FeePrice,
    assign_structure,
    configure_structure,
    generate_fees,
    prepare_run,
    process_bs_monthly_billing,
    request_bs_monthly_billing,
    send_fee_reminders,
    set_monthly_billing_due_days,
)
from packs.school.students.models import Enrollment
from packs.school.students.services import link_guardian, register_student
from shared.finance.models import ChargeItem, DiscountRule
from shared.notify.models import Channel, Message, Template
from test_finance import setup_finance
from test_kernel import add_member
from test_school_sis import setup_school

pytestmark = pytest.mark.django_db


def test_absence_sms_is_cutoff_scoped_and_idempotent() -> None:
    tenant = Tenant.objects.create(slug="attendance", name="Attendance")
    teacher = add_member(tenant, "attendance@example.test", role="admin")
    with tenant_scope(tenant.pk):
        _, year, _, section = setup_school()
        student = register_student(
            {"first_name": "Maya", "last_name": "Shah"},
            year_id=year.pk,
            section_id=section.pk,
        )
        guardian = create_person({"first_name": "Rekha", "last_name": "Shah"})
        add_contact(guardian.pk, phone="+9779800000000", email="", whatsapp=False)
        link_guardian(student.pk, guardian.pk, primary=True)
        Template.objects.create(
            channel=Channel.SMS, language="en", code="absent", body="${student} was absent."
        )
        TenantSetting.objects.create(
            key="school-absence-sms",
            value={"cutoff": "11:15", "template": "absent"},
        )
        day = min(year.ends_on, timezone.localdate())
        enrollment = Enrollment.objects.get(student=student)
        mark_attendance(
            user=teacher.user,
            year_id=year.pk,
            section_id=section.pk,
            day=day,
            period="",
            marks={enrollment.pk: AttendanceRecord.Status.ABSENT},
        )
        assert absent_alerts(datetime.combine(day, time(11, 0))) == 0
        absent_alerts(datetime.combine(day, time(11, 15)))
        absent_alerts(datetime.combine(day, time(11, 30)))
        assert Message.objects.count() == 1


def test_fee_generation_deduplicates_and_applies_sibling_discount() -> None:
    tenant = Tenant.objects.create(slug="school-fees", name="School Fees")
    with tenant_scope(tenant.pk):
        _, year, _, section = setup_school()
        finance = setup_finance()
        one = register_student(
            {"first_name": "Maya", "last_name": "Shah"},
            year_id=year.pk,
            section_id=section.pk,
        )
        two = register_student(
            {"first_name": "Sita", "last_name": "Shah"},
            year_id=year.pk,
            section_id=section.pk,
        )
        guardian = create_person({"first_name": "Rekha", "last_name": "Shah"})
        add_contact(guardian.pk, phone="+9779800000000", email="", whatsapp=False)
        link_guardian(one.pk, guardian.pk, primary=True)
        link_guardian(two.pk, guardian.pk, primary=True)
        rule = DiscountRule.objects.create(
            name="Sibling",
            kind=DiscountRule.Kind.SIBLING,
            basis_points=1250,
        )
        structure = configure_structure(
            year_id=year.pk,
            classroom_id=section.classroom_id,
            name="Tuition",
            lines=[FeePrice(finance.charge.pk, 10000, rule.pk)],
        )
        assign_structure(
            structure_id=structure.pk, student_id=one.pk, overrides={}, scholarship=False
        )
        today = timezone.localdate()
        run = prepare_run(structure.pk, "term-1", today)
        assert generate_fees(run.pk).count == 1
        assert generate_fees(run.pk).count == 1
        bill = FeeBill.objects.get(run=run)
        assert bill.invoice.total == 8750
        Template.objects.create(
            channel=Channel.SMS, language="en", code="fee", body="${student} due ${amount}."
        )
        TenantSetting.objects.create(
            key="school-fee-sms",
            value={"cutoff": "09:30", "template": "fee"},
        )
        assert send_fee_reminders(datetime.combine(today, time(9))) == 0
        send_fee_reminders(datetime.combine(today, time(9, 40)))
        send_fee_reminders(datetime.combine(today, time(11)))
        assert Message.objects.count() == 1
        send_fee_reminders(datetime.combine(today + timedelta(days=1), time(12)))
        assert Message.objects.count() == 2


def test_bs_monthly_billing_previews_and_only_bills_monthly_lines() -> None:
    tenant = Tenant.objects.create(slug="monthly-fees", name="Monthly Fees")
    with tenant_scope(tenant.pk):
        year, _, _, section = setup_school()
        finance = setup_finance()
        one_time_charge = ChargeItem.objects.create(
            name="Admission",
            default_price=4000,
            income_account=finance.income,
        )
        student = register_student(
            {"first_name": "Asha", "last_name": "Karki"},
            year_id=year.pk,
            section_id=section.pk,
        )
        structure = configure_structure(
            year_id=year.pk,
            classroom_id=section.classroom_id,
            name="Monthly",
            lines=[
                FeePrice(finance.charge.pk, 10000),
                FeePrice(
                    one_time_charge.pk,
                    4000,
                    frequency=FeeLine.Frequency.ONE_TIME,
                ),
            ],
        )
        assign_structure(
            structure_id=structure.pk, student_id=student.pk, overrides={}, scholarship=False
        )
        set_monthly_billing_due_days(5)
        future_date = timezone.localdate() + timedelta(days=60)
        period = convert_date(future_date.isoformat(), "AD").bs[:7]
        issue_date = convert_date(f"{period}-01", "BS").ad
        preview = request_bs_monthly_billing(
            period=period,
            due_days_after_issue=5,
            dry_run=True,
            key="monthly-preview",
        )
        process_bs_monthly_billing(preview.pk)
        preview.refresh_from_db()
        assert preview.status == "preview"
        assert preview.count == 1
        assert FeeBill.objects.count() == 0

        billing = request_bs_monthly_billing(
            period=period,
            due_days_after_issue=5,
            dry_run=False,
            key="monthly-actual",
        )
        process_bs_monthly_billing(billing.pk)
        billing.refresh_from_db()
        bill = FeeBill.objects.get()
        assert billing.status == "done"
        assert billing.due_on == issue_date + timedelta(days=5)
        assert bill.invoice.total == 10000
        assert (
            request_bs_monthly_billing(
                period=period,
                due_days_after_issue=5,
                dry_run=False,
                key="monthly-actual",
            ).pk
            == billing.pk
        )
