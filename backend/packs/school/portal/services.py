from datetime import date
from hashlib import sha256
from urllib.parse import urlsplit
from uuid import UUID

from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils.translation import gettext as _
from kernel.accounts.models import User
from kernel.files.models import FileAsset
from kernel.rbac.services import has_permission

from packs.school.academics.models import AcademicYear, Section, TeacherAssignment
from packs.school.homework.models import Homework
from packs.school.notices.models import Notice
from packs.school.portal.models import PushSubscription, Thread, ThreadMessage
from packs.school.portal.selectors import child, teachers_for, threads_for


def scoped_teacher(
    user: User,
    year_id: UUID,
    section_id: UUID | None,
    subject_id: UUID | None = None,
) -> None:
    if has_permission(user, "school.academics.manage"):
        return
    if section_id is None:
        raise PermissionDenied
    rows = TeacherAssignment.objects.filter(
        teacher=user,
        academic_year_id=year_id,
        section_id=section_id,
        is_void=False,
    )
    if subject_id:
        rows = rows.filter(subject_id=subject_id)
    if not rows.exists():
        raise PermissionDenied


@transaction.atomic
def publish_notice(
    user: User,
    year_id: UUID,
    section_id: UUID | None,
    title: str,
    body: str,
    published_on: date,
) -> Notice:
    scoped_teacher(user, year_id, section_id)
    year = AcademicYear.objects.get(pk=year_id, is_void=False)
    if section_id:
        Section.objects.get(pk=section_id, is_void=False)
    return Notice.objects.create(
        year=year,
        section_id=section_id,
        title=title,
        body=body,
        published_on=published_on,
    )


@transaction.atomic
def post_homework(
    user: User,
    year_id: UUID,
    section_id: UUID,
    subject_id: UUID,
    title: str,
    instructions: str,
    due_on: date,
    file_id: UUID | None,
    allow_late: bool = False,
) -> Homework:
    scoped_teacher(user, year_id, section_id, subject_id)
    year = AcademicYear.objects.get(pk=year_id, is_void=False)
    if not year.starts_on <= due_on <= year.ends_on:
        raise ValidationError(_("Choose a due date within the academic year."))
    if file_id:
        FileAsset.objects.get(
            pk=file_id, owner=user, is_void=False, scan_status=FileAsset.ScanStatus.CLEAN
        )
    return Homework.objects.create(
        year=year,
        section_id=section_id,
        subject_id=subject_id,
        title=title,
        instructions=instructions,
        due_on=due_on,
        file_id=file_id,
        allow_late=allow_late,
    )


@transaction.atomic
def open_thread(user: User, student_id: UUID, teacher_id: UUID, subject: str, body: str) -> Thread:
    student = child(user, student_id)
    teacher = teachers_for(student).get(user_id=teacher_id, is_void=False)
    thread, _created = Thread.objects.get_or_create(
        student=student,
        teacher_id=teacher.user_id,
        guardian=user,
        subject=subject,
        is_void=False,
    )
    reply(user, thread.pk, body)
    return thread


@transaction.atomic
def reply(user: User, thread_id: UUID, body: str) -> ThreadMessage:
    thread = threads_for(user).get(pk=thread_id)
    message = ThreadMessage.objects.create(thread=thread, author=user, body=body)
    thread.save()
    return message


@transaction.atomic
def register_push(user: User, endpoint: str, p256dh: str, auth: str) -> PushSubscription:
    parsed = urlsplit(endpoint)
    try:
        valid_port = parsed.port in (None, 443)
    except ValueError as exc:
        raise ValidationError(_("The push subscription endpoint is not supported.")) from exc
    if (
        parsed.scheme != "https"
        or parsed.hostname not in settings.WEB_PUSH_HOSTS
        or parsed.username is not None
        or parsed.password is not None
        or not valid_port
    ):
        raise ValidationError(_("The push subscription endpoint is not supported."))
    key = sha256(endpoint.encode()).hexdigest()
    row, created = PushSubscription.objects.select_for_update().get_or_create(
        user=user,
        endpoint_hash=key,
        defaults={"endpoint": endpoint, "p256dh": p256dh, "auth": auth},
    )
    if not created and (row.p256dh != p256dh or row.auth != auth):
        row.p256dh, row.auth = p256dh, auth
        row.save()
    return row
