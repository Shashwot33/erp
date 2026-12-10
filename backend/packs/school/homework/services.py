from datetime import date
from decimal import Decimal
from hashlib import sha256
from uuid import UUID

from django.core.exceptions import ValidationError
from django.core.files.storage import storages
from django.core.files.uploadedfile import UploadedFile
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _
from kernel.accounts.models import User
from kernel.files.services import FILE_LIMIT, upload
from shared.notify.models import Channel, Template
from shared.notify.services import enqueue_in_app

from packs.school.homework.models import Homework, Submission
from packs.school.homework.selectors import (
    REVIEW_NOTIFICATION,
    assigned_homework,
    eligible_students,
    submission_files_enabled,
    submissions_for,
)
from packs.school.students.models import Enrollment, StudentProfile
from packs.school.students.selectors import active_guardian_accounts


@transaction.atomic
def submit_homework(
    user: User,
    student_id: UUID,
    homework_id: UUID,
    body: str = "",
    attachment: UploadedFile | None = None,
) -> Submission:
    student = StudentProfile.objects.select_for_update().get(
        pk=student_id, account=user, is_void=False, status=StudentProfile.Status.ACTIVE
    )
    homework = Homework.objects.get(pk=homework_id, is_void=False)
    if not body and attachment is None:
        raise ValidationError(_("Enter an answer or attach a file."))
    if attachment is not None and (
        attachment.size is None or not 0 < attachment.size <= FILE_LIMIT
    ):
        raise ValidationError(_("Upload a file between 1 byte and 20 MB."))
    existing = (
        Submission.objects.filter(homework=homework, student=student, is_void=False)
        .select_related("attachment")
        .first()
    )
    if existing:
        identical_file = existing.attachment is None and attachment is None
        if existing.attachment is not None and attachment is not None:
            digest = sha256()
            for chunk in attachment.chunks():
                digest.update(chunk)
            identical_file = digest.hexdigest() == existing.attachment.checksum
        if existing.paper_received_on is not None or existing.body != body or not identical_file:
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
    asset = None
    if attachment is not None:
        if not submission_files_enabled():
            raise ValidationError(_("Homework file submissions are disabled for this school."))
        asset = upload(attachment, user)
    try:
        return Submission.objects.create(
            homework=homework, student=student, body=body, late=late, attachment=asset
        )
    except Exception:
        if asset is not None:
            storages["default"].delete(asset.key)
        raise


@transaction.atomic
def mark_paper_submission(
    user: User, homework_id: UUID, student_id: UUID, received_on: date | None = None
) -> Submission:
    homework = assigned_homework(user).get(pk=homework_id)
    student = eligible_students(homework).select_for_update(of=("self",)).get(pk=student_id)
    today = timezone.localdate()
    day = received_on or today
    existing = Submission.objects.filter(homework=homework, student=student, is_void=False).first()
    if existing:
        if existing.paper_received_on is not None and (
            received_on is None or existing.paper_received_on == day
        ):
            return existing
        raise ValidationError(_("Homework has already been submitted."))
    if day > today:
        raise ValidationError(_("The hand-in date cannot be in the future."))
    late = day > homework.due_on
    if late and not homework.allow_late:
        raise ValidationError(_("This assignment is closed."))
    return Submission.objects.create(
        homework=homework, student=student, paper_received_on=day, late=late
    )


@transaction.atomic
def publish_submission_review(
    user: User,
    homework_id: UUID,
    submission_id: UUID,
    *,
    marks: Decimal,
    max_marks: Decimal,
    feedback: str,
    version: int,
) -> Submission:
    homework = assigned_homework(user).get(pk=homework_id)
    row = submissions_for(homework).select_for_update(of=("self",)).get(pk=submission_id)
    if (
        not marks.is_finite()
        or not max_marks.is_finite()
        or not 0 <= marks <= max_marks
        or max_marks <= 0
    ):
        raise ValidationError(_("The marks must be between zero and the maximum."))
    if (row.marks, row.max_marks, row.feedback) == (marks, max_marks, feedback):
        return row
    if row.version != version:
        raise ValidationError(_("This submission has changed. Reload it before sharing marks."))
    row.marks = marks
    row.max_marks = max_marks
    row.feedback = feedback
    row.reviewed_at = timezone.now()
    row.save()
    notify_review_shared(row)
    return row


def notify_review_shared(row: Submission) -> None:
    recipients = set(active_guardian_accounts(row.student_id))
    if row.student.account_id is not None:
        recipients.add(row.student.account_id)
    if not recipients:
        return
    code = REVIEW_NOTIFICATION
    Template.objects.get_or_create(
        code=code,
        channel=Channel.IN_APP,
        language="en",
        defaults={
            "subject": "Homework reviewed / गृहकार्यको मूल्याङ्कन भयो",
            "body": (
                "Your teacher shared marks and feedback. Open Homework to view them.\n"
                "शिक्षकले प्राप्ताङ्क र प्रतिक्रिया साझा गर्नुभएको छ। हेर्न गृहकार्य खोल्नुहोस्।"
            ),
        },
    )
    for recipient in sorted(recipients):
        enqueue_in_app(
            code,
            key=f"{code}:{row.pk}:{row.version}:{recipient}",
            user_id=recipient,
            values={},
        )
