from uuid import UUID

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _
from kernel.accounts.models import User

from packs.school.homework.models import Homework, Submission
from packs.school.students.models import Enrollment, StudentProfile


@transaction.atomic
def submit_text(user: User, student_id: UUID, homework_id: UUID, body: str) -> Submission:
    student = StudentProfile.objects.select_for_update().get(
        pk=student_id, account=user, is_void=False
    )
    homework = Homework.objects.get(pk=homework_id, is_void=False)
    existing = Submission.objects.filter(homework=homework, student=student, is_void=False).first()
    if existing:
        if existing.body != body:
            raise ValidationError(_("Homework has already been submitted."))
        return existing
    Enrollment.objects.get(
        student=student,
        academic_year_id=homework.year_id,
        academic_year__active=True,
        section_id=homework.section_id,
        is_void=False,
    )
    late = timezone.localdate() > homework.due_on
    if late and not homework.allow_late:
        raise ValidationError(_("This assignment is closed."))
    return Submission.objects.create(homework=homework, student=student, body=body, late=late)
