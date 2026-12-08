from datetime import date, time
from uuid import UUID

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils.translation import gettext as _
from kernel.accounts.models import Membership
from kernel.tenancy.context import tenant_id
from kernel.tenancy.models import Tenant

from packs.school.academics.models import (
    AcademicYear,
    Class,
    ClassSubject,
    Program,
    Section,
    Subject,
    TeacherAssignment,
    TimetableSlot,
)


@transaction.atomic
def create_year(
    *, name: str, starts_on: date, ends_on: date, calendar: str, active: bool
) -> AcademicYear:
    if starts_on > ends_on:
        raise ValidationError(_("The academic dates are out of order."))
    key = tenant_id()
    if key is None:
        raise ValidationError(_("An active tenant is required."))
    Tenant.objects.select_for_update().get(pk=key)
    if active:
        existing = AcademicYear.objects.filter(active=True, is_void=False).first()
        if existing:
            existing.active = False
            existing.save()
    return AcademicYear.objects.create(
        name=name, starts_on=starts_on, ends_on=ends_on, calendar=calendar, active=active
    )


@transaction.atomic
def create_class(*, program: str, name: str, order: int, sections: list[str]) -> Class:
    if not sections or len(sections) != len(set(sections)):
        raise ValidationError(_("Provide distinct section names."))
    level, _created = Program.objects.get_or_create(name=program, is_void=False)
    room = Class.objects.create(program=level, name=name, order=order)
    for name in sections:
        Section.objects.create(classroom=room, name=name)
    return room


@transaction.atomic
def assign_teacher(
    *, member_id: UUID, year_id: UUID, section_id: UUID, subject_id: UUID
) -> TeacherAssignment:
    member = Membership.objects.get(pk=member_id, is_void=False)
    section = Section.objects.get(pk=section_id, is_void=False)
    year = AcademicYear.objects.get(pk=year_id, is_void=False)
    course = ClassSubject.objects.get(
        classroom_id=section.classroom_id,
        subject_id=subject_id,
        is_void=False,
    )
    assignment, _created = TeacherAssignment.objects.get_or_create(
        teacher_id=member.user_id,
        academic_year=year,
        section=section,
        subject_id=course.subject_id,
        is_void=False,
    )
    return assignment


@transaction.atomic
def configure_subject(classroom_id: UUID, name: str, code: str) -> Subject:
    classroom = Class.objects.select_for_update().get(pk=classroom_id, is_void=False)
    subject, _created = Subject.objects.get_or_create(
        code=code, is_void=False, defaults={"name": name}
    )
    ClassSubject.objects.get_or_create(classroom=classroom, subject=subject)
    return subject


@transaction.atomic
def configure_slot(
    assignment_id: UUID, weekday: int, starts_at: time, ends_at: time
) -> TimetableSlot:
    key = tenant_id()
    if key is None:
        raise ValidationError(_("An active tenant is required."))
    Tenant.objects.select_for_update().get(pk=key)
    assignment = TeacherAssignment.objects.get(pk=assignment_id, is_void=False)
    if not 0 <= weekday <= 6 or starts_at >= ends_at:
        raise ValidationError(_("Choose a weekday and valid lesson times."))
    if (
        TimetableSlot.objects.filter(
            weekday=weekday,
            starts_at__lt=ends_at,
            ends_at__gt=starts_at,
            assignment__academic_year_id=assignment.academic_year_id,
            is_void=False,
            assignment__is_void=False,
        )
        .filter(
            Q(assignment__teacher_id=assignment.teacher_id)
            | Q(assignment__section_id=assignment.section_id)
        )
        .exists()
    ):
        raise ValidationError(_("The lesson overlaps a teacher or section timetable slot."))
    return TimetableSlot.objects.create(
        assignment=assignment, weekday=weekday, starts_at=starts_at, ends_at=ends_at
    )
