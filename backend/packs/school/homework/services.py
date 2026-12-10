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

from packs.school.homework.models import Homework, Submission
from packs.school.homework.selectors import submission_files_enabled
from packs.school.students.models import Enrollment, StudentProfile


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
        if existing.body != body or not identical_file:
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
