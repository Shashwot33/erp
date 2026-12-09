from datetime import date, datetime
from typing import Any
from uuid import UUID
from zipfile import BadZipFile, ZipFile

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import UploadedFile
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _
from openpyxl import load_workbook  # type: ignore[import-untyped]
from openpyxl.utils.exceptions import InvalidFileException  # type: ignore[import-untyped]

from packs.school.academics.models import AcademicYear, Section
from packs.school.students.accounts import attach_student
from packs.school.students.models import StudentProfile
from packs.school.students.services import register_student

HEADERS = ("first_name", "last_name", "dob", "admission_number")


def parse_sheet(file: UploadedFile) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    if file.size is None or file.size > 5 * 1024 * 1024:
        raise ValidationError(_("Upload an Excel workbook under 5 MB."))
    try:
        with ZipFile(file) as archive:
            parts = archive.infolist()
            if len(parts) > 500 or sum(part.file_size for part in parts) > 30 * 1024 * 1024:
                raise ValidationError(_("The workbook contains too much expanded data."))
        file.seek(0)
        workbook = load_workbook(file, read_only=True, data_only=True, keep_links=False)
    except (InvalidFileException, BadZipFile, ValueError, KeyError, OSError) as exc:
        raise ValidationError(_("The Excel workbook could not be read.")) from exc
    rows: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    seen: set[str] = set()
    try:
        sheet = workbook.active
        if sheet is None:
            raise ValidationError(_("The Excel workbook has no worksheet."))
        cells = sheet.iter_rows(values_only=True, max_col=len(HEADERS))
        if tuple(next(cells, ())) != HEADERS:
            raise ValidationError(_("Use the student import template columns in order."))
        for row, values in enumerate(cells, start=2):
            if row > 2001:
                raise ValidationError(_("One import can include at most 2,000 rows."))
            if not any(value is not None for value in values):
                continue
            first, last, raw_dob, number = values
            first, last, number = (str(value or "").strip() for value in (first, last, number))
            problems = []
            if not first or not last or max(len(first), len(last)) > 100:
                problems.append(
                    _("First and last names are required and limited to 100 characters.")
                )
            if (
                len(number) > 100
                or number
                and (number in seen or StudentProfile.objects.filter(number=number).exists())
            ):
                problems.append(_("The admission number is duplicate or too long."))
            if number:
                seen.add(number)
            dob = None
            try:
                if isinstance(raw_dob, datetime):
                    dob = raw_dob.date()
                elif raw_dob is not None:
                    dob = date.fromisoformat(str(raw_dob))
                if dob is not None and dob > timezone.localdate():
                    raise ValueError
            except ValueError:
                problems.append(_("Enter a valid Gregorian date of birth."))
            if problems:
                errors.append({"row": row, "errors": problems})
            else:
                rows.append({"first_name": first, "last_name": last, "dob": dob, "number": number})
    finally:
        workbook.close()
    return rows, errors


@transaction.atomic
def import_students(
    file: UploadedFile, *, year_id: UUID, section_id: UUID, dry_run: bool
) -> dict[str, Any]:
    AcademicYear.objects.get(pk=year_id, is_void=False)
    Section.objects.get(pk=section_id, is_void=False)
    rows, errors = parse_sheet(file)
    created = 0
    if not errors and not dry_run:
        for row in rows:
            number = row.pop("number") or None
            student = register_student(row, year_id=year_id, section_id=section_id, number=number)
            attach_student(student)
            created += 1
    return {"valid_rows": len(rows), "created": created, "errors": errors, "dry_run": dry_run}
