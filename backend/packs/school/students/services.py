from typing import Any
from uuid import UUID

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.translation import gettext as _
from kernel.accounts.models import Membership
from kernel.events.catalogue import EventKind
from kernel.events.services import publish
from kernel.people.ids import next_identifier
from kernel.people.models import Person, PersonRelation, PersonRole
from kernel.people.services import add_role, create_person
from kernel.tenancy.models import TenantSetting

from packs.school.academics.models import AcademicYear, Section
from packs.school.students.models import (
    DirectoryLink,
    Enrollment,
    GuardianLink,
    PromotionBatch,
    PromotionEntry,
    StudentProfile,
)


@transaction.atomic
def register_student(
    data: dict[str, Any], *, year_id: UUID, section_id: UUID, number: str | None = None
) -> StudentProfile:
    year = AcademicYear.objects.get(pk=year_id, is_void=False)
    section = Section.objects.get(pk=section_id, is_void=False, classroom__is_void=False)
    person = create_person(data)
    return enrol_person(person, year, section, number)


@transaction.atomic
def enrol_person(
    person: Person,
    year: AcademicYear,
    section: Section,
    number: str | None = None,
) -> StudentProfile:
    Person.objects.select_for_update().get(pk=person.pk, is_void=False)
    existing = StudentProfile.objects.filter(person=person, is_void=False).first()
    if existing:
        if existing.enrollments.filter(academic_year=year, section=section, is_void=False).exists():
            return existing
        raise ValidationError(_("This person already has a student profile."))
    TenantSetting.objects.get_or_create(
        key="id-admission",
        defaults={"value": {"prefix": "ADM", "format": "{prefix}-{year}-{seq:04d}"}},
    )
    add_role(person.pk, PersonRole.Kind.STUDENT)
    student = StudentProfile.objects.create(
        person=person, number=number or next_identifier("admission")
    )
    enrollment = Enrollment.objects.create(student=student, academic_year=year, section=section)
    publish(EventKind.STUDENT_ADMITTED, enrollment.pk)
    return student


def promotion_preview(
    source_id: UUID,
    target_id: UUID,
    section_id: UUID,
    excluded: list[UUID],
) -> dict[str, list[UUID]]:
    source = AcademicYear.objects.get(pk=source_id, is_void=False)
    target = AcademicYear.objects.get(pk=target_id, is_void=False)
    if target.starts_on <= source.ends_on:
        raise ValidationError(_("Choose a later academic year."))
    source_rows = list(
        Enrollment.objects.filter(
            academic_year=source,
            section_id=section_id,
            is_void=False,
            student__is_void=False,
            student__status=StudentProfile.Status.ACTIVE,
        )
        .order_by("id")
        .values_list("student_id", flat=True)
    )
    already = set(
        Enrollment.objects.filter(
            academic_year=target, is_void=False, student_id__in=source_rows
        ).values_list("student_id", flat=True)
    )
    exceptions = set(excluded) | already
    return {
        "eligible": [pk for pk in source_rows if pk not in exceptions],
        "skipped": [pk for pk in source_rows if pk in exceptions],
    }


@transaction.atomic
def promote(
    *,
    source_id: UUID,
    target_id: UUID,
    section_id: UUID,
    next_section_id: UUID,
    excluded: list[UUID],
) -> PromotionBatch:
    target = AcademicYear.objects.select_for_update().get(pk=target_id, is_void=False)
    source_section = Section.objects.select_related("classroom").get(pk=section_id, is_void=False)
    next_section = Section.objects.select_related("classroom").get(
        pk=next_section_id, is_void=False
    )
    if (
        source_section.classroom.program_id != next_section.classroom.program_id
        or next_section.classroom.order != source_section.classroom.order + 1
    ):
        raise ValidationError(_("The destination must be the next class in the same program."))
    rows = promotion_preview(source_id, target_id, section_id, excluded)
    if not rows["eligible"]:
        raise ValidationError(_("There are no eligible students to promote."))
    batch = PromotionBatch.objects.create(
        source_id=source_id,
        target=target,
        source_section=source_section,
        target_section=next_section,
    )
    for key in rows["eligible"]:
        enrollment = Enrollment.objects.create(
            student_id=key, academic_year=target, section=next_section
        )
        PromotionEntry.objects.create(
            batch=batch, enrollment=enrollment, initial_version=enrollment.version
        )
    return batch


@transaction.atomic
def rollback_promotion(batch_id: UUID) -> PromotionBatch:
    from packs.school.attendance.models import AttendanceRecord
    from packs.school.exams.models import MarkEntry

    batch = PromotionBatch.objects.select_for_update().get(pk=batch_id, is_void=False)
    if batch.rolled_back:
        return batch
    for item in batch.entries.filter(is_void=False):
        enrollment = Enrollment.objects.select_for_update().get(pk=item.enrollment_id)
        if (
            enrollment.is_void
            or enrollment.version != item.initial_version
            or AttendanceRecord.objects.filter(enrollment=enrollment, is_void=False).exists()
            or MarkEntry.objects.filter(enrollment=enrollment, is_void=False).exists()
        ):
            raise ValidationError(_("An enrollment changed after promotion."))
        enrollment.is_void = True
        enrollment.save()
        item.is_void = True
        item.save()
    batch.rolled_back = True
    batch.save()
    return batch


@transaction.atomic
def link_guardian(
    student_id: UUID,
    person_id: UUID,
    membership_id: UUID | None = None,
    *,
    primary: bool = False,
    can_pickup: bool = False,
) -> GuardianLink:
    student = StudentProfile.objects.select_for_update().get(pk=student_id, is_void=False)
    person = Person.objects.get(pk=person_id, is_void=False)
    if person.pk == student.person_id:
        raise ValidationError(_("A student cannot be their own guardian."))
    account = (
        Membership.objects.get(pk=membership_id, is_void=False).user_id if membership_id else None
    )
    if (
        primary
        and GuardianLink.objects.filter(student=student, is_primary=True, is_void=False).exists()
    ):
        raise ValidationError(_("This student already has a primary guardian."))
    relation, _created = PersonRelation.objects.get_or_create(
        person=person,
        related_person_id=student.person_id,
        kind=PersonRelation.Kind.GUARDIAN,
        is_void=False,
    )
    add_role(person.pk, PersonRole.Kind.GUARDIAN)
    return GuardianLink.objects.create(
        student=student,
        relation=relation,
        account_id=account,
        is_primary=primary,
        can_pickup=can_pickup,
    )


@transaction.atomic
def end_enrollment(student_id: UUID, status: str) -> StudentProfile:
    allowed = {
        StudentProfile.Status.TRANSFERRED,
        StudentProfile.Status.GRADUATED,
        StudentProfile.Status.DROPPED,
    }
    if status not in allowed:
        raise ValidationError(_("Select a school departure status."))
    student = StudentProfile.objects.select_for_update().get(pk=student_id, is_void=False)
    if student.status == status:
        return student
    if student.status != StudentProfile.Status.ACTIVE:
        raise ValidationError(_("This student has already left the school."))
    student.status = status
    student.save()
    return student


@transaction.atomic
def link_directory_records(kind: str, source_id: UUID, primary_id: UUID) -> DirectoryLink:
    from packs.school.students.directory import people

    if source_id == primary_id:
        raise ValidationError(_("Choose two different directory records."))
    ids = (source_id, primary_id)
    locked = list(
        Person.objects.select_for_update().filter(pk__in=ids, is_void=False).order_by("pk")
    )
    if len(locked) != 2 or people(kind, "").filter(pk__in=ids).count() != 2:
        raise Person.DoesNotExist()
    links = DirectoryLink.objects.filter(kind=kind, is_void=False)
    existing = links.filter(source_id=source_id).first()
    if existing and existing.primary_id == primary_id:
        return existing
    if (
        existing
        or links.filter(source_id=primary_id).exists()
        or links.filter(primary_id=source_id).exists()
    ):
        raise ValidationError(_("Undo the existing grouping before linking these records."))
    return DirectoryLink.objects.create(kind=kind, source_id=source_id, primary_id=primary_id)


@transaction.atomic
def unlink_directory_records(kind: str, link_id: UUID) -> None:
    link = DirectoryLink.objects.select_for_update().get(pk=link_id, kind=kind)
    if not link.is_void:
        link.is_void = True
        link.save()
