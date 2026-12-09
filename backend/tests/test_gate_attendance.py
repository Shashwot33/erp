from datetime import datetime, time
from unittest.mock import patch
from uuid import uuid4

import pytest
from django.core.management import call_command
from django.test import override_settings
from django.utils import timezone
from kernel.audit.models import AuditEvent
from kernel.tenancy.context import tenant_scope
from kernel.tenancy.models import FeatureFlag, Tenant, TenantSetting
from packs.school.attendance.gate_import import SETTING, import_gate_arrivals
from packs.school.attendance.models import AttendanceRecord, StudentLeave
from packs.school.attendance.services import mark_attendance
from packs.school.gate.services import scan_card
from packs.school.pilot.demo import demo_user
from packs.school.students.models import Enrollment
from packs.school.wallet.models import Wallet, WalletCard
from shared.workflow.models import WorkflowDefinition, WorkflowInstance


@pytest.mark.django_db
@override_settings(DEBUG=True, DEV_ROLE_SWITCH=True)
def test_gate_projection_respects_cutoff_leave_and_teacher_marks() -> None:
    call_command("seed_demo_school")
    school = Tenant.objects.get(slug="demo-school")
    other = Tenant.objects.create(slug="gate-attendance-other", name="Other")
    day = timezone.localdate()
    tz = timezone.get_default_timezone()

    def at(hour: int, minute: int = 0) -> datetime:
        return timezone.make_aware(datetime.combine(day, time(hour, minute)), tz)

    with tenant_scope(school.pk):
        first, second, excused, outbound = [
            Enrollment.objects.get(student__number=f"DEMO-{index:03}") for index in range(1, 5)
        ]
        user = demo_user("admin")
        definition = WorkflowDefinition.objects.create(code="projection-leave", label="Leave")
        leave = StudentLeave.objects.create(
            enrollment=excused, starts_on=day, ends_on=day, reason="Approved leave"
        )
        leave.approval = WorkflowInstance.objects.create(
            definition=definition,
            object_type="school_attendance.studentleave",
            object_id=leave.pk,
            status="approved",
            requested_by=user,
        )
        leave.save()
        for row, when, direction in (
            (first, at(8, 30), "in"),
            (first, at(9), "in"),
            (second, at(8, 31), "in"),
            (excused, at(8, 15), "in"),
            (outbound, at(8), "out"),
        ):
            wallet, _ = Wallet.objects.get_or_create(
                student=row.student, defaults={"paisa_per_token": 100}
            )
            card, _ = WalletCard.objects.get_or_create(wallet=wallet)
            with patch("django.utils.timezone.now", return_value=when):
                scan_card(card.pk, direction, uuid4())

        assert import_gate_arrivals(at(10)) == 0
        FeatureFlag.objects.create(code=SETTING, enabled=True)
        TenantSetting.objects.create(key=SETTING, value={"cutoff": "08:30"})
        assert import_gate_arrivals(at(10)) == 2
        assert import_gate_arrivals(at(10)) == 0
        assert set(AttendanceRecord.objects.values_list("enrollment_id", "status", "source")) == {
            (first.pk, "present", "gate"),
            (second.pk, "late", "gate"),
        }
        mark_attendance(
            user=user,
            year_id=second.academic_year_id,
            section_id=second.section_id,
            day=day,
            period="",
            marks={second.pk: "present"},
        )
        assert import_gate_arrivals(at(10)) == 0
        manual = AttendanceRecord.objects.get(enrollment=second)
        assert (manual.status, manual.source) == ("present", "manual")
        assert AuditEvent.objects.filter(object_id=manual.pk, action="update").exists()
    with tenant_scope(other.pk):
        FeatureFlag.objects.create(code=SETTING, enabled=True)
        TenantSetting.objects.create(key=SETTING, value={"cutoff": "08:30"})
        assert import_gate_arrivals(at(10)) == 0
        assert not AttendanceRecord.objects.exists()
