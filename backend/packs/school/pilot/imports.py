import csv
import re
from collections.abc import Callable
from datetime import datetime
from io import StringIO
from typing import Any
from zipfile import BadZipFile, ZipFile

from django.core.exceptions import ObjectDoesNotExist, ValidationError
from django.core.files.uploadedfile import UploadedFile
from django.core.validators import validate_email
from django.db import IntegrityError, transaction
from django.utils.translation import gettext as _
from openpyxl import load_workbook  # type: ignore[import-untyped]

from packs.school.pilot import services

GUARDIAN_COLUMNS = ("guardian_first_name", "guardian_last_name", "guardian_email", "guardian_phone")

COLUMNS = {
    "students": (
        "first_name",
        "last_name",
        "dob",
        "number",
        "year_id",
        "section_id",
        "email",
        "phone",
        *GUARDIAN_COLUMNS,
    ),
    "guardians": ("first_name", "last_name", "student_number", "email", "phone", "primary"),
    "staff": ("first_name", "last_name", "employee_code"),
    "opening_balances": ("student_number", "reference", "paisa", "date", "equity_account"),
}
OPERATIONS: dict[str, Callable[[dict[str, str]], None]] = {
    "students": services.import_student,
    "guardians": services.import_guardian,
    "staff": services.import_staff,
    "opening_balances": services.import_opening,
}
OPTIONAL = {"email", "phone", "dob", "primary", "number", *GUARDIAN_COLUMNS}


def table(file: UploadedFile) -> list[tuple[Any, ...]]:
    if file.size is None or file.size > 5 * 1024 * 1024:
        raise ValidationError(_("Upload an import file under 5 MB."))
    if (file.name or "").lower().endswith(".csv"):
        try:
            return [tuple(row) for row in csv.reader(StringIO(file.read().decode("utf-8-sig")))]
        except (UnicodeError, csv.Error) as exc:
            raise ValidationError(_("Upload a UTF-8 CSV file.")) from exc
    if not (file.name or "").lower().endswith(".xlsx"):
        raise ValidationError(_("Upload a CSV or XLSX file."))
    try:
        with ZipFile(file) as archive:
            if sum(part.file_size for part in archive.infolist()) > 30 * 1024 * 1024:
                raise ValueError
        file.seek(0)
        workbook = load_workbook(file, read_only=True, data_only=True, keep_links=False)
        try:
            sheet = workbook.active
            if sheet is None or sheet.max_row > 2001 or sheet.max_column > 30:
                raise ValueError
            return list(sheet.iter_rows(values_only=True))
        finally:
            workbook.close()
    except (BadZipFile, ValueError, OSError, KeyError, TypeError) as exc:
        raise ValidationError(_("The Excel workbook could not be read.")) from exc


def clean(columns: tuple[str, ...], cells: tuple[Any, ...]) -> dict[str, str]:
    if len(cells) != len(columns):
        raise ValidationError(_("The column count does not match the template."))
    row = {
        column: (
            value.date().isoformat()
            if isinstance(value, datetime) and column in {"dob", "date"}
            else str(value if value is not None else "").strip()
        )
        for column, value in zip(columns, cells, strict=True)
    }
    if any(not value for column, value in row.items() if column not in OPTIONAL):
        raise ValidationError(_("One or more required fields are empty."))
    if row.get("guardian_email") or row.get("guardian_phone"):
        if not row["guardian_first_name"] or not row["guardian_last_name"]:
            raise ValidationError(_("Enter both guardian names."))
        if row["guardian_email"]:
            validate_email(row["guardian_email"])
    if row.get("email"):
        validate_email(row["email"])
    if row.get("phone") and not re.fullmatch(r"\+[1-9][0-9]{7,14}", row["phone"]):
        raise ValidationError(_("Use an international phone number beginning with +."))
    if any(
        len(row.get(key, "")) > 100 for key in ("first_name", "last_name", "number", "reference")
    ):
        raise ValidationError(_("A name or identifier is too long."))
    if "primary" in row and row["primary"].lower() not in {"", "true", "false"}:
        raise ValidationError(_("Use true or false in the primary guardian column."))
    for key in ("reference", "employee_code", "equity_account"):
        if key in row and (
            len(row[key]) > {"reference": 100, "employee_code": 60, "equity_account": 40}[key]
            or not re.fullmatch(r"[a-zA-Z0-9_-]+", row[key])
        ):
            raise ValidationError(_("Use letters, digits, hyphens, or underscores in codes."))
    return row


@transaction.atomic
def run_import(file: UploadedFile, *, kind: str, dry_run: bool) -> dict[str, Any]:
    columns = COLUMNS[kind]
    rows = table(file)
    if rows and kind == "students" and rows[0] == columns[: -len(GUARDIAN_COLUMNS)]:
        columns = columns[: -len(GUARDIAN_COLUMNS)]
    if not rows or rows[0] != columns or len(rows) > 2001:
        raise ValidationError(_("Use the import template and include at most 2,000 rows."))
    good = 0
    errors = []
    for number, cells in enumerate(rows[1:], start=2):
        if not any(value not in (None, "") for value in cells):
            continue
        try:
            with transaction.atomic():
                OPERATIONS[kind](clean(columns, cells))
            good += 1
        except ValidationError as exc:
            errors.append({"row": number, "messages": exc.messages})
        except (ValueError, ObjectDoesNotExist, IntegrityError):
            errors.append(
                {"row": number, "messages": [_("Invalid, unknown, or duplicate record.")]}
            )
    commit = not dry_run and not errors
    if not commit:
        transaction.set_rollback(True)
    return {"valid_rows": good, "applied": good if commit else 0, "errors": errors}
