from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any
from uuid import UUID

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _
from kernel.accounts.models import User
from kernel.audit.services import record
from kernel.rbac.services import has_permission
from shared.workflow.models import WorkflowInstance
from shared.workflow.services import start_workflow

from packs.school.academics.models import TeacherAssignment
from packs.school.exams.models import (
    Exam,
    ExamComponent,
    GradeBand,
    MarkEntry,
    Rank,
    Result,
)
from packs.school.students.models import Enrollment


@dataclass(frozen=True)
class Mark:
    enrollment_id: UUID
    marks: int
    absent: bool = False


def exam_enrollments(exam: Exam) -> list[Enrollment]:
    query = Enrollment.objects.filter(
        academic_year_id=exam.term.academic_year_id,
        section_id=exam.section_id,
        is_void=False,
        student__is_void=False,
    )
    if exam.supplementary_for_id:
        failed = Result.objects.filter(
            exam_id=exam.supplementary_for_id,
            passed=False,
            is_void=False,
        ).values("enrollment_id")
        query = query.filter(pk__in=failed)
    return list(query.select_related("student__person").order_by("id"))


def authorize_component(user: User, component: ExamComponent) -> None:
    if has_permission(user, "school.exams.manage"):
        return
    exam = component.exam_subject.exam
    if not TeacherAssignment.objects.filter(
        teacher=user,
        section_id=exam.section_id,
        academic_year_id=exam.term.academic_year_id,
        subject_id=component.exam_subject.subject_id,
        is_void=False,
    ).exists():
        raise PermissionDenied


@transaction.atomic
def enter_marks(user: User, component_id: UUID, entries: list[Mark]) -> int:
    component = ExamComponent.objects.select_related("exam_subject__exam__term").get(
        pk=component_id, is_void=False
    )
    authorize_component(user, component)
    exam = Exam.objects.select_for_update().get(pk=component.exam_subject.exam_id)
    if exam.published_on is not None:
        raise ValidationError(_("Marks cannot change while results are scheduled or published."))
    students = {row.pk for row in exam_enrollments(exam)}
    if len({mark.enrollment_id for mark in entries}) != len(entries):
        raise ValidationError(_("Submit each enrollment only once."))
    for mark in entries:
        if (
            mark.enrollment_id not in students
            or not 0 <= mark.marks <= component.full_marks
            or mark.absent
            and mark.marks != 0
        ):
            raise ValidationError(_("A mark is invalid for this exam component."))
        row, created = MarkEntry.objects.select_for_update().get_or_create(
            enrollment_id=mark.enrollment_id,
            component=component,
            defaults={"marks": mark.marks, "absent": mark.absent},
        )
        if not created:
            if row.locked or row.is_void:
                raise ValidationError(_("A locked or void mark cannot be edited."))
            row.marks, row.absent = mark.marks, mark.absent
            row.save()
    if exam.results_ready and entries:
        exam.results_ready = False
        exam.save()
    return len(entries)


@transaction.atomic
def lock_marks(exam_id: UUID) -> int:
    exam = Exam.objects.select_for_update().get(pk=exam_id, is_void=False)
    rows = MarkEntry.objects.filter(component__exam_subject__exam=exam, locked=False, is_void=False)
    count = 0
    for row in rows:
        row.locked = True
        row.save()
        count += 1
    return count


def request_unlock(user: User, exam_id: UUID) -> WorkflowInstance:
    return start_workflow("marks-unlock", Exam.objects.get(pk=exam_id, is_void=False), user)


@transaction.atomic
def unlock_marks(user: User, exam_id: UUID, approval_id: UUID) -> int:
    exam = Exam.objects.select_for_update().get(pk=exam_id, is_void=False)
    if exam.published_on is not None:
        raise ValidationError(_("Published or scheduled results cannot be unlocked."))
    approval = WorkflowInstance.objects.get(
        pk=approval_id,
        definition__code="marks-unlock",
        object_type=exam._meta.label_lower,
        object_id=exam.pk,
        requested_by=user,
        status="approved",
        is_void=False,
    )
    rows = MarkEntry.objects.filter(component__exam_subject__exam=exam, locked=True, is_void=False)
    count = 0
    for row in rows:
        row.locked = False
        row.save()
        count += 1
    exam.results_ready = False
    exam.save()
    approval.is_void = True
    approval.save()
    record("marks_unlocked", exam._meta.label_lower, exam.pk, after={"approval": str(approval.pk)})
    return count


def subject_result(
    score: int,
    threshold: int,
    *,
    component_pass: bool,
    absent: bool,
    grace: int,
    grace_remaining: int,
) -> tuple[int, bool, int]:
    if absent or not component_pass:
        return score, False, 0
    shortfall = threshold - score
    if shortfall <= 0:
        return score, True, 0
    if grace_remaining and shortfall <= grace:
        return threshold, True, shortfall
    return score, False, 0


def grade_for(score: int, bands: list[GradeBand]) -> GradeBand:
    matching = [band for band in bands if band.minimum <= score <= band.maximum]
    if len(matching) != 1:
        raise ValidationError(_("Grade bands must cover each calculated score exactly once."))
    return matching[0]


def calculate_results(exam: Exam, *, require_lock: bool) -> list[dict[str, Any]]:
    subjects = list(
        exam.subjects.filter(is_void=False)
        .select_related("subject")
        .prefetch_related("components")
        .order_by("subject__code", "id")
    )
    if not subjects:
        raise ValidationError(_("Configure exam subjects before computing results."))
    required = set(exam.policy.required_subjects)
    if required - {row.subject.code for row in subjects}:
        raise ValidationError(_("The exam is missing compulsory subjects."))
    bands = list(exam.policy.scheme.bands.filter(is_void=False).order_by("minimum"))
    if not bands:
        raise ValidationError(_("Choose a grading scheme with configured bands."))
    entries = MarkEntry.objects.filter(
        component__exam_subject__exam=exam, is_void=False
    ).select_related("component")
    entered = {(row.enrollment_id, row.component_id): row for row in entries}
    enrollments = exam_enrollments(exam)
    if not enrollments:
        raise ValidationError(_("There are no eligible students for this exam."))
    results: list[dict[str, Any]] = []
    for enrollment in enrollments:
        details: list[dict[str, Any]] = []
        grace_used = 0
        for row in subjects:
            components = [item for item in row.components.all() if not item.is_void]
            if sum(item.weight for item in components) != 10000:
                raise ValidationError(_("Each subject must have component weights totalling 100%."))
            score, absent, component_pass = 0, False, True
            for component in components:
                mark = entered.get((enrollment.pk, component.pk))
                if mark is None or (require_lock and not mark.locked):
                    raise ValidationError(_("Enter and lock every mark before saving results."))
                absent |= mark.absent
                component_pass &= mark.marks >= component.pass_marks
                score += (
                    mark.marks * component.weight + component.full_marks // 2
                ) // component.full_marks
            score, passed, grace = subject_result(
                score,
                row.pass_basis_points,
                component_pass=component_pass or not exam.policy.require_component_pass,
                absent=absent,
                grace=exam.policy.grace_basis_points,
                grace_remaining=exam.policy.grace_subject_limit - grace_used,
            )
            grace_used += int(grace > 0)
            band = grade_for(score, bands)
            details.append(
                {
                    "subject": row.subject.name,
                    "code": row.subject.code,
                    "score": score,
                    "pass": passed,
                    "grade": band.grade,
                    "points": band.points,
                    "remark": band.remark,
                    "absent": absent,
                    "grace": grace,
                }
            )
        eligible = [row for row in details if not required or row["code"] in required]
        results.append(
            {
                "enrollment_id": enrollment.pk,
                "number": enrollment.student.number,
                "score": sum(row["score"] for row in details) // len(details),
                "grade_points": sum(row["points"] for row in details) // len(details),
                "passed": all(row["pass"] for row in eligible),
                "details": details,
                "rank": None,
            }
        )
    key = "grade_points" if exam.policy.score_mode == "gpa" else "score"
    ranked = sorted([item for item in results if item["passed"]], key=lambda item: -item[key])
    previous = None
    rank = 0
    for position, item in enumerate(ranked, start=1):
        if previous != item[key]:
            rank = rank + 1 if exam.policy.rank_method == "dense" else position
            previous = item[key]
        item["rank"] = rank
    return results


@transaction.atomic
def compute_results(exam_id: UUID, *, dry_run: bool) -> list[dict[str, Any]]:
    exam = (
        Exam.objects.select_for_update()
        .select_related("term", "policy__scheme")
        .get(
            pk=exam_id,
            is_void=False,
        )
    )
    if exam.published_on is not None and not dry_run:
        raise ValidationError(_("Published or scheduled results cannot be recalculated."))
    rows = calculate_results(exam, require_lock=not dry_run)
    if not dry_run:
        for row in rows:
            values = {key: row[key] for key in ("score", "grade_points", "passed", "details")}
            result, created = Result.objects.get_or_create(
                exam=exam,
                enrollment_id=row["enrollment_id"],
                defaults=values,
            )
            if not created and any(getattr(result, key) != value for key, value in values.items()):
                for key, value in values.items():
                    setattr(result, key, value)
                result.save()
            rank, _created = Rank.objects.get_or_create(
                result=result, defaults={"position": row["rank"]}
            )
            if rank.position != row["rank"]:
                rank.position = row["rank"]
                rank.save()
        if not exam.results_ready:
            exam.results_ready = True
            exam.save()
    return rows


@transaction.atomic
def publish_results(exam_id: UUID, on: date) -> Exam:
    exam = Exam.objects.select_for_update().get(pk=exam_id, is_void=False)
    if not exam.results_ready or on < timezone.localdate():
        raise ValidationError(_("Compute results and choose today or a future publication date."))
    exam.published_on = on
    exam.save()
    return exam
