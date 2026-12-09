from datetime import date, datetime, time
from uuid import UUID

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _
from kernel.accounts.models import User
from kernel.people.models import PersonContact
from kernel.rbac.services import has_permission
from kernel.tenancy.models import TenantSetting
from shared.notify.models import Channel, Template
from shared.notify.services import enqueue
from shared.workflow.services import start_workflow

from packs.school.academics.models import AcademicYear, TeacherAssignment
from packs.school.attendance.models import AttendanceRecord, DeviceEvent, StudentLeave
from packs.school.students.models import Enrollment, GuardianLink
from packs.school.students.selectors import visible_students


def can_mark(user: User, year_id: UUID, section_id: UUID) -> bool:
    return (
        has_permission(user, "school.attendance.manage")
        or TeacherAssignment.objects.filter(
            teacher=user,
            academic_year_id=year_id,
            section_id=section_id,
            is_void=False,
        ).exists()
    )


def attendance_enrollments(user: User, year_id: UUID, section_id: UUID) -> list[Enrollment]:
    if not can_mark(user, year_id, section_id):
        raise PermissionDenied
    return list(
        Enrollment.objects.filter(
            academic_year_id=year_id,
            section_id=section_id,
            is_void=False,
            student__is_void=False,
        )
        .select_related("student__person")
        .order_by("student__person__last_name", "id")
    )


@transaction.atomic
def mark_attendance(
    *,
    user: User,
    year_id: UUID,
    section_id: UUID,
    day: date,
    period: str,
    marks: dict[UUID, str],
    source: str = "manual",
) -> int:
    if not can_mark(user, year_id, section_id):
        raise PermissionDenied
    year = AcademicYear.objects.get(pk=year_id, is_void=False)
    if not year.starts_on <= day <= min(year.ends_on, timezone.localdate()):
        raise ValidationError(_("Attendance must fall within the academic year through today."))
    rows = list(
        Enrollment.objects.select_for_update()
        .filter(
            pk__in=marks,
            academic_year=year,
            section_id=section_id,
            is_void=False,
            student__is_void=False,
        )
        .order_by("id")
    )
    if len(rows) != len(marks) or set(marks.values()) - set(AttendanceRecord.Status.values):
        raise ValidationError(
            _("Every mark must reference an enrolled student and a valid status.")
        )
    for enrollment in rows:
        row, created = AttendanceRecord.objects.get_or_create(
            enrollment=enrollment,
            day=day,
            period=period,
            is_void=False,
            defaults={"status": marks[enrollment.pk], "source": source},
        )
        if not created and (
            row.status != marks[enrollment.pk] or (row.source == "gate" and source == "manual")
        ):
            row.status = marks[enrollment.pk]
            row.source = source
            row.save()
    return len(rows)


@transaction.atomic
def file_leave(
    *,
    user: User,
    enrollment_id: UUID,
    starts_on: date,
    ends_on: date,
    reason: str,
) -> StudentLeave:
    enrollment = Enrollment.objects.get(
        pk=enrollment_id, student_id__in=visible_students(user).values("pk"), is_void=False
    )
    year = enrollment.academic_year
    if not year.starts_on <= starts_on <= ends_on <= year.ends_on:
        raise ValidationError(_("Leave dates must fall within the academic year."))
    row = StudentLeave.objects.create(
        enrollment=enrollment,
        starts_on=starts_on,
        ends_on=ends_on,
        reason=reason,
    )
    row.approval = start_workflow("student-leave", row, user)
    row.save()
    return row


def guardian_phone(student_id: UUID) -> tuple[str, UUID | None] | None:
    link = (
        GuardianLink.objects.filter(
            student_id=student_id,
            is_primary=True,
            is_void=False,
            relation__is_void=False,
        )
        .select_related("relation")
        .first()
    )
    if not link:
        return None
    phone = (
        PersonContact.objects.filter(person_id=link.relation.person_id, is_void=False)
        .exclude(phone="")
        .order_by("created_at", "id")
        .values_list("phone", flat=True)
        .first()
    )
    return (phone, link.account_id) if phone else None


def due_schedule(setting: str, now: datetime) -> dict[str, str] | None:
    row = TenantSetting.objects.filter(key=setting, is_void=False).first()
    if not row or not isinstance(row.value, dict):
        return None
    when, template, language = (
        row.value.get("cutoff"),
        row.value.get("template"),
        row.value.get("language", "en"),
    )
    if not isinstance(when, str) or not isinstance(template, str) or not isinstance(language, str):
        return None
    try:
        if now.time() < time.fromisoformat(when):
            return None
    except ValueError:
        return None
    return {"template": template, "language": language}


def absent_alerts(now: datetime) -> int:
    setting = due_schedule("school-absence-sms", now)
    if setting is None:
        return 0
    template = Template.objects.filter(
        code=setting["template"], language=setting["language"], channel=Channel.SMS, is_void=False
    ).first()
    if not template:
        return 0
    count = 0
    records = AttendanceRecord.objects.filter(
        day=now.date(),
        period="",
        status=AttendanceRecord.Status.ABSENT,
        is_void=False,
        enrollment__is_void=False,
    ).select_related("enrollment__student__person")
    for row in records:
        person = row.enrollment.student.person
        guardian = guardian_phone(row.enrollment.student_id)
        if guardian is not None:
            phone, account = guardian
            enqueue(
                template,
                key=f"absence:{row.enrollment.student_id}:{row.day}",
                destination=phone,
                user_id=account,
                values={
                    "student": f"{person.first_name} {person.last_name}",
                    "date": row.day.isoformat(),
                },
            )
            count += 1
    return count


@transaction.atomic
def record_device_event(
    user: User, event_id: str, enrollment_id: UUID, day: date
) -> AttendanceRecord:
    enrollment = Enrollment.objects.select_for_update().get(pk=enrollment_id, is_void=False)
    existing = (
        DeviceEvent.objects.filter(event_id=event_id, is_void=False)
        .select_related("record")
        .first()
    )
    if existing:
        if existing.record.enrollment_id != enrollment_id or existing.record.day != day:
            raise ValidationError(_("The device event ID is already assigned to another record."))
        return existing.record
    mark_attendance(
        user=user,
        year_id=enrollment.academic_year_id,
        section_id=enrollment.section_id,
        day=day,
        period="",
        marks={enrollment.pk: AttendanceRecord.Status.PRESENT},
        source="device",
    )
    record = AttendanceRecord.objects.get(enrollment=enrollment, day=day, period="", is_void=False)
    DeviceEvent.objects.create(event_id=event_id, record=record)
    return record
