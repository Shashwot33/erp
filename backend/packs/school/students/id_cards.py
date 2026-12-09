from uuid import UUID

from django.core.exceptions import ValidationError
from django.http import Http404
from django.utils.translation import gettext as _
from kernel.audit.services import record
from kernel.files.pdf import render_pdf
from kernel.tenancy.context import tenant_id
from kernel.tenancy.models import FeatureFlag, Tenant

from packs.school.students.models import StudentProfile


def enabled() -> bool:
    return FeatureFlag.objects.filter(code="school-id-cards", enabled=True, is_void=False).exists()


def student_cards(student_ids: list[UUID], layout: str, language: str) -> bytes:
    if not enabled():
        raise Http404
    if not student_ids or len(student_ids) > 40 or len(set(student_ids)) != len(student_ids):
        raise ValidationError(_("Choose between one and 40 different students."))
    if layout == "card" and len(student_ids) != 1:
        raise ValidationError(_("Choose one student for the single-card layout."))
    key = tenant_id()
    if key is None:
        raise Http404
    tenant = Tenant.objects.get(pk=key)
    rows = (
        StudentProfile.objects.filter(
            pk__in=student_ids,
            status=StudentProfile.Status.ACTIVE,
            is_void=False,
            person__is_void=False,
        )
        .select_related("person")
        .in_bulk()
    )
    if len(rows) != len(student_ids):
        raise Http404
    pages = []
    page_size = 1 if layout == "card" else 8
    for start in range(0, len(student_ids), page_size):
        pages.append([rows[key] for key in student_ids[start : start + page_size]])
    content = render_pdf(
        "students/id_cards.html",
        {
            "school": tenant.name,
            "pages": pages,
            "single": layout == "card",
            "language": language,
            "heading": "विद्यार्थी परिचयपत्र" if language == "ne" else "Student ID card",
            "number_label": "विद्यार्थी नम्बर" if language == "ne" else "Student number",
        },
    )
    for key in student_ids:
        record("read_sensitive", "school_students.id_card", key, after={"layout": layout})
    return content
