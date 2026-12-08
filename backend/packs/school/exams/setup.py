from datetime import date
from typing import Any
from uuid import UUID

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.translation import gettext as _

from packs.school.academics.models import AcademicYear, ClassSubject, Section
from packs.school.exams.models import (
    AssessmentType,
    Exam,
    ExamComponent,
    ExamSubject,
    ExamTerm,
    GradeBand,
    GradeScheme,
    ResultPolicy,
)


@transaction.atomic
def configure_policy(
    *,
    code: str,
    name: str,
    bands: list[dict[str, Any]],
    score_mode: str,
    rank_method: str,
    required_subjects: list[str],
    grace_basis_points: int,
    grace_subject_limit: int,
    require_component_pass: bool,
) -> ResultPolicy:
    expected = 0
    for band in sorted(bands, key=lambda item: item["minimum"]):
        if band["minimum"] != expected or band["maximum"] < band["minimum"]:
            raise ValidationError(_("Grade bands must cover 0 through 10,000 without overlap."))
        expected = band["maximum"] + 1
    if expected != 10001 or GradeScheme.objects.filter(code=code).exists():
        raise ValidationError(_("Choose a unique scheme code and cover the full score range."))
    scheme = GradeScheme.objects.create(code=code, name=name)
    for band in bands:
        GradeBand.objects.create(scheme=scheme, **band)
    return ResultPolicy.objects.create(
        name=name,
        scheme=scheme,
        score_mode=score_mode,
        rank_method=rank_method,
        required_subjects=required_subjects,
        grace_basis_points=grace_basis_points,
        grace_subject_limit=grace_subject_limit,
        require_component_pass=require_component_pass,
    )


@transaction.atomic
def configure_exam(
    *,
    year_id: UUID,
    section_id: UUID,
    policy_id: UUID,
    name: str,
    term: str,
    starts_on: date,
    ends_on: date,
    subjects: list[dict[str, Any]],
    supplementary_id: UUID | None,
) -> Exam:
    year = AcademicYear.objects.get(pk=year_id, is_void=False)
    section = Section.objects.get(pk=section_id, is_void=False)
    if not year.starts_on <= starts_on <= ends_on <= year.ends_on:
        raise ValidationError(_("The exam term must fall within its academic year."))
    policy = ResultPolicy.objects.get(pk=policy_id, is_void=False)
    supplementary = None
    if supplementary_id:
        supplementary = Exam.objects.get(
            pk=supplementary_id,
            section=section,
            term__academic_year=year,
            results_ready=True,
            is_void=False,
        )
    term_row, _created = ExamTerm.objects.get_or_create(
        academic_year=year,
        name=term,
        starts_on=starts_on,
        ends_on=ends_on,
        is_void=False,
    )
    exam = Exam.objects.create(
        term=term_row,
        section=section,
        policy=policy,
        name=name,
        supplementary_for=supplementary,
    )
    seen: set[UUID] = set()
    for subject in subjects:
        subject_id = subject["subject_id"]
        components = subject["components"]
        if (
            subject_id in seen
            or not starts_on <= subject["exam_date"] <= ends_on
            or sum(component["weight"] for component in components) != 10000
        ):
            raise ValidationError(_("Check subject dates and component weights."))
        seen.add(subject_id)
        course = ClassSubject.objects.get(
            classroom_id=section.classroom_id, subject_id=subject_id, is_void=False
        )
        row = ExamSubject.objects.create(
            exam=exam,
            subject_id=course.subject_id,
            exam_date=subject["exam_date"],
            starts_at=subject["starts_at"],
            pass_basis_points=subject["pass_basis_points"],
        )
        component_codes: set[str] = set()
        for component in components:
            code = component["code"]
            if code in component_codes or component["pass_marks"] > component["full_marks"]:
                raise ValidationError(_("Check assessment codes and pass marks."))
            component_codes.add(code)
            assessment, _created = AssessmentType.objects.get_or_create(
                code=code,
                defaults={"name": component["name"], "weight": component["weight"]},
                is_void=False,
            )
            ExamComponent.objects.create(
                exam_subject=row,
                assessment_type=assessment,
                full_marks=component["full_marks"],
                pass_marks=component["pass_marks"],
                weight=component["weight"],
            )
    return exam
