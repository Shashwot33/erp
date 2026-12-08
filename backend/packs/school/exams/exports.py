from base64 import b64encode
from io import BytesIO
from typing import Any
from uuid import UUID
from zipfile import BadZipFile, ZipFile

from django.core.exceptions import ValidationError
from django.core.files.storage import storages
from django.core.files.uploadedfile import UploadedFile
from django.utils.translation import gettext as _
from kernel.accounts.models import User
from kernel.files.models import FileAsset
from kernel.files.pdf import pdf_asset
from kernel.tenancy.context import tenant_id
from openpyxl import Workbook, load_workbook  # type: ignore[import-untyped]

from packs.school.exams.models import ExamComponent, MarkEntry, MarksheetTemplate, Result
from packs.school.exams.services import Mark, authorize_component, enter_marks, exam_enrollments

HEADERS = ("enrollment_id", "name", "marks", "absent")
COLUMNS = ("subject", "score", "grade", "points", "remark")


def mark_template(user: User, component_id: UUID) -> bytes:
    component = ExamComponent.objects.select_related("exam_subject__exam__term").get(
        pk=component_id
    )
    authorize_component(user, component)
    exam = component.exam_subject.exam
    workbook = Workbook(write_only=True)
    sheet = workbook.create_sheet("Marks")
    sheet.append(list(HEADERS))
    existing = {
        mark.enrollment_id: mark
        for mark in MarkEntry.objects.filter(
            component=component,
            is_void=False,
        )
    }
    for enrollment in exam_enrollments(exam):
        mark = existing.get(enrollment.pk)
        person = enrollment.student.person
        name = f"{person.first_name} {person.last_name}"
        if name.lstrip().startswith(("=", "+", "-", "@")):
            name = f"'{name}"
        sheet.append(
            [str(enrollment.pk), name, mark.marks if mark else None, mark.absent if mark else False]
        )
    buffer = BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def mark_import(user: User, component_id: UUID, file: UploadedFile) -> int:
    if file.size is None or file.size > 5 * 1024 * 1024:
        raise ValidationError(_("Upload an Excel workbook under 5 MB."))
    try:
        with ZipFile(file) as archive:
            if sum(part.file_size for part in archive.infolist()) > 30 * 1024 * 1024:
                raise ValueError("Too much expanded data")
        file.seek(0)
        workbook = load_workbook(file, read_only=True, data_only=True, keep_links=False)
    except (BadZipFile, OSError, ValueError, KeyError) as exc:
        raise ValidationError(_("The marks workbook could not be read.")) from exc
    marks = []
    try:
        sheet = workbook.active
        if sheet is None:
            raise ValidationError(_("The marks workbook has no worksheet."))
        rows = sheet.iter_rows(max_col=4, values_only=True)
        if tuple(next(rows, ())) != HEADERS:
            raise ValidationError(_("Use the downloaded marks template."))
        for index, (key, _name, points, absent) in enumerate(rows, start=2):
            if index > 2001:
                raise ValidationError(_("A marks import can include at most 2,000 rows."))
            if not key and points is None:
                continue
            try:
                if type(absent) not in {bool, type(None)} or (
                    not absent and type(points) is not int
                ):
                    raise ValueError
                marks.append(
                    Mark(UUID(str(key)), points if points is not None else 0, bool(absent))
                )
            except (TypeError, ValueError) as exc:
                raise ValidationError(_("Invalid mark on row %(row)s.") % {"row": index}) from exc
    finally:
        workbook.close()
    return enter_marks(user, component_id, marks)


def template_context(template: MarksheetTemplate, result: Result, *, kind: str) -> dict[str, Any]:
    layout = template.layout
    if not isinstance(layout, dict):
        raise ValidationError(_("Configure a marksheet template layout."))
    columns = layout.get("columns", list(COLUMNS))
    if (
        not isinstance(columns, list)
        or not columns
        or any(column not in COLUMNS for column in columns)
    ):
        raise ValidationError(_("A marksheet template includes an unsupported column."))
    labels = {
        "marksheet": _("Marksheet"),
        "report-card": _("Report card"),
        "character": _("Character certificate"),
    }
    student = result.enrollment.student
    logo_url = ""
    if layout.get("logo"):
        logo = FileAsset.objects.get(
            pk=layout["logo"],
            is_void=False,
            scan_status=FileAsset.ScanStatus.CLEAN,
            mime__in=["image/png", "image/jpeg"],
            size__lte=1024 * 1024,
        )
        with storages["default"].open(logo.key) as stream:
            logo_url = f"data:{logo.mime};base64,{b64encode(stream.read()).decode()}"
    return {
        "title": layout.get("header", labels[kind]),
        "logo_url": logo_url,
        "student": f"{student.person.first_name} {student.person.last_name}",
        "number": student.number,
        "exam": result.exam.name,
        "columns": columns if kind != "character" else [],
        "rows": [[row.get(column, "") for column in columns] for row in result.details],
        "remarks": layout.get("remarks", ""),
        "signatures": layout.get("signatures", []),
        "grade_points": f"{result.grade_points // 100}.{result.grade_points % 100:02d}",
    }


def result_asset_key(result: Result, template: MarksheetTemplate, kind: str) -> str:
    version = f"{template.pk}-{template.version}-{result.version}-{kind}.pdf"
    return f"tenants/{tenant_id()}/exams/{result.pk}/{version}"


def render_result_pdf(
    owner: User,
    result: Result,
    template: MarksheetTemplate,
    kind: str,
) -> FileAsset:
    return pdf_asset(
        owner=owner,
        key=result_asset_key(result, template, kind),
        name=f"{kind}-{result.enrollment.student.number}.pdf",
        template="exams/marksheet.html",
        context=template_context(template, result, kind=kind),
    )
