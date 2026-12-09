from django.db import models
from kernel.tenancy.models import BaseModel

from packs.school.academics.models import AcademicYear, Section, Subject
from packs.school.students.models import Enrollment


class GradeScheme(BaseModel):
    code = models.SlugField(max_length=60)
    name = models.CharField(max_length=130)
    is_example = models.BooleanField(default=False)

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(fields=["tenant", "code"], name="school_grade_scheme_code")
        ]


class GradeBand(BaseModel):
    scheme = models.ForeignKey(GradeScheme, on_delete=models.PROTECT, related_name="bands")
    minimum = models.PositiveIntegerField()
    maximum = models.PositiveIntegerField()
    grade = models.CharField(max_length=10)
    points = models.PositiveIntegerField()
    remark = models.CharField(max_length=150, blank=True)

    class Meta(BaseModel.Meta):
        constraints = [
            models.CheckConstraint(
                condition=models.Q(minimum__lte=models.F("maximum"), maximum__lte=10000),
                name="school_grade_band_bounds",
            )
        ]


class AssessmentType(BaseModel):
    name = models.CharField(max_length=100)
    code = models.SlugField(max_length=40)
    weight = models.PositiveIntegerField()


class ExamTerm(BaseModel):
    academic_year = models.ForeignKey(AcademicYear, on_delete=models.PROTECT)
    name = models.CharField(max_length=120)
    starts_on = models.DateField()
    ends_on = models.DateField()


class ResultPolicy(BaseModel):
    name = models.CharField(max_length=120)
    scheme = models.ForeignKey(GradeScheme, on_delete=models.PROTECT)
    score_mode = models.CharField(
        max_length=10, choices=[("percentage", "Percentage"), ("gpa", "GPA")]
    )
    rank_method = models.CharField(
        max_length=12, choices=[("dense", "Dense"), ("competition", "Competition")]
    )
    required_subjects = models.JSONField(default=list)
    grace_basis_points = models.PositiveIntegerField(default=0)
    grace_subject_limit = models.PositiveSmallIntegerField(default=0)
    require_component_pass = models.BooleanField(default=True)


class Exam(BaseModel):
    term = models.ForeignKey(ExamTerm, on_delete=models.PROTECT)
    section = models.ForeignKey(Section, on_delete=models.PROTECT)
    policy = models.ForeignKey(ResultPolicy, on_delete=models.PROTECT)
    name = models.CharField(max_length=120)
    supplementary_for = models.ForeignKey("self", on_delete=models.PROTECT, null=True, blank=True)
    published_on = models.DateField(null=True, blank=True)
    results_ready = models.BooleanField(default=False)


class ExamSubject(BaseModel):
    exam = models.ForeignKey(Exam, on_delete=models.PROTECT, related_name="subjects")
    subject = models.ForeignKey(Subject, on_delete=models.PROTECT)
    exam_date = models.DateField()
    starts_at = models.TimeField()
    pass_basis_points = models.PositiveIntegerField()

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(fields=["exam", "subject"], name="school_exam_subject_unique")
        ]


class ExamComponent(BaseModel):
    exam_subject = models.ForeignKey(
        ExamSubject, on_delete=models.PROTECT, related_name="components"
    )
    assessment_type = models.ForeignKey(AssessmentType, on_delete=models.PROTECT)
    full_marks = models.PositiveIntegerField()
    pass_marks = models.PositiveIntegerField()
    weight = models.PositiveIntegerField()

    class Meta(BaseModel.Meta):
        constraints = [
            models.CheckConstraint(
                condition=models.Q(
                    full_marks__gt=0,
                    pass_marks__lte=models.F("full_marks"),
                    weight__gt=0,
                    weight__lte=10000,
                ),
                name="school_exam_component_bounds",
            ),
            models.UniqueConstraint(
                fields=["exam_subject", "assessment_type"], name="school_exam_component_type"
            ),
        ]


class MarkEntry(BaseModel):
    enrollment = models.ForeignKey(Enrollment, on_delete=models.PROTECT)
    component = models.ForeignKey(ExamComponent, on_delete=models.PROTECT)
    marks = models.PositiveIntegerField(default=0)
    absent = models.BooleanField(default=False)
    locked = models.BooleanField(default=False)

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(
                fields=["enrollment", "component"], name="school_mark_per_component"
            ),
            models.CheckConstraint(
                condition=models.Q(absent=False) | models.Q(marks=0),
                name="school_absent_mark_zero",
            ),
        ]


class Result(BaseModel):
    exam = models.ForeignKey(Exam, on_delete=models.PROTECT)
    enrollment = models.ForeignKey(Enrollment, on_delete=models.PROTECT)
    score = models.PositiveIntegerField()
    grade_points = models.PositiveIntegerField()
    passed = models.BooleanField()
    details = models.JSONField(default=list)

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(fields=["exam", "enrollment"], name="school_result_unique")
        ]


class Rank(BaseModel):
    result = models.OneToOneField(Result, on_delete=models.PROTECT, related_name="rank")
    position = models.PositiveIntegerField(null=True)


class MarksheetTemplate(BaseModel):
    name = models.CharField(max_length=150)
    layout = models.JSONField(default=dict)


class QuestionDraft(BaseModel):
    author = models.ForeignKey("accounts.User", on_delete=models.PROTECT, related_name="+")
    reviewed_by = models.ForeignKey(
        "accounts.User", on_delete=models.PROTECT, related_name="+", null=True
    )
    subject = models.CharField(max_length=100)
    chapter = models.CharField(max_length=120)
    language = models.CharField(max_length=2)
    prompt = models.CharField(max_length=500)
    marks = models.PositiveSmallIntegerField()
    fingerprint = models.CharField(max_length=64)

    @property
    def approved(self) -> bool:
        return self.reviewed_by_id is not None

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(
                fields=["tenant", "fingerprint"], name="school_question_unique"
            ),
            models.CheckConstraint(
                condition=models.Q(marks__gt=0, language__in=("en", "ne"))
                & ~models.Q(author=models.F("reviewed_by")),
                name="school_question_validation",
            ),
        ]
