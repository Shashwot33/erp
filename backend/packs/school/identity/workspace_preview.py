from dataclasses import dataclass, field
from datetime import date, time
from typing import Protocol
from uuid import UUID

from kernel.tenancy.models import FeatureFlag

from packs.school.academics.models import AcademicYear, TeacherAssignment
from packs.school.exams.models import ExamSubject
from packs.school.students.models import Enrollment, StudentProfile


@dataclass(frozen=True)
class ClassroomCourse:
    reference: str
    section_name: str
    subject_name: str
    students: tuple[UUID, ...]


@dataclass(frozen=True)
class CalendarExam:
    reference: UUID
    name: str
    day: date
    starts_at: time


@dataclass(frozen=True)
class CourseworkGrade:
    course_reference: str
    student_reference: UUID
    coursework_reference: str
    score_basis_points: int


class WorkspaceAdapter(Protocol):
    def sync_course(self, course: ClassroomCourse) -> None: ...
    def sync_exam(self, exam: CalendarExam) -> None: ...
    def read_grades(self, course_reference: str) -> tuple[CourseworkGrade, ...]: ...


@dataclass
class FakeWorkspaceAdapter:
    courses: dict[str, ClassroomCourse] = field(default_factory=dict)
    exams: dict[UUID, CalendarExam] = field(default_factory=dict)
    grades: tuple[CourseworkGrade, ...] = ()

    def sync_course(self, course: ClassroomCourse) -> None:
        self.courses[course.reference] = course

    def sync_exam(self, exam: CalendarExam) -> None:
        self.exams[exam.reference] = exam

    def read_grades(self, course_reference: str) -> tuple[CourseworkGrade, ...]:
        return tuple(grade for grade in self.grades if grade.course_reference == course_reference)


def enabled() -> bool:
    return FeatureFlag.objects.filter(
        code="school-workspace-preview", enabled=True, is_void=False
    ).exists()


def sync_preview(year_id: UUID, adapter: WorkspaceAdapter) -> dict[str, int]:
    year = AcademicYear.objects.get(pk=year_id, is_void=False)
    assignments = (
        TeacherAssignment.objects.filter(
            academic_year=year,
            is_void=False,
            section__is_void=False,
            section__classroom__is_void=False,
            subject__is_void=False,
        )
        .values(
            "section_id", "section__name", "section__classroom__name", "subject_id", "subject__name"
        )
        .distinct()
        .order_by("section_id", "subject_id")
    )
    rosters: dict[UUID, list[UUID]] = {}
    enrollments = (
        Enrollment.objects.filter(
            academic_year=year,
            is_void=False,
            student__is_void=False,
            student__status=StudentProfile.Status.ACTIVE,
        )
        .order_by("student_id")
        .values_list("section_id", "student_id")
    )
    for section_id, student_id in enrollments:
        rosters.setdefault(section_id, []).append(student_id)

    courses = members = grades = 0
    for assignment in assignments:
        section = assignment["section_id"]
        ref = f"{year.pk}:{section}:{assignment['subject_id']}"
        roster = tuple(rosters.get(section, []))
        section_name = f"{assignment['section__classroom__name']} · {assignment['section__name']}"
        adapter.sync_course(
            ClassroomCourse(
                reference=ref,
                section_name=section_name,
                subject_name=assignment["subject__name"],
                students=roster,
            )
        )
        registered = set(roster)
        valid = {
            (grade.student_reference, grade.coursework_reference)
            for grade in adapter.read_grades(ref)
            if grade.course_reference == ref
            and grade.student_reference in registered
            and grade.coursework_reference
            and 0 <= grade.score_basis_points <= 10000
        }
        grades += len(valid)
        courses += 1
        members += len(roster)
    events = 0
    for item in (
        ExamSubject.objects.filter(
            is_void=False,
            exam__is_void=False,
            exam__term__academic_year=year,
            exam__term__is_void=False,
        )
        .select_related("exam", "subject")
        .order_by("exam_date", "starts_at", "pk")
    ):
        adapter.sync_exam(
            CalendarExam(
                item.pk, f"{item.exam.name} · {item.subject.name}", item.exam_date, item.starts_at
            )
        )
        events += 1
    return {
        "courses": courses,
        "roster_entries": members,
        "exam_events": events,
        "valid_grades": grades,
    }
