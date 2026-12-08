import base64
import json
from datetime import date
from uuid import UUID

from cryptography.fernet import Fernet, InvalidToken
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import HttpResponse
from django.utils.crypto import salted_hmac
from django.utils.translation import gettext as _
from kernel.audit.services import record

from shared.hr.models import Employee, Payslip
from shared.reports.exports import csv_response

BANK_COLUMNS = ("employee_code", "name", "bank", "account_number", "amount_paisa")


def cipher() -> Fernet:
    key = salted_hmac("sansar.hr.bank-details", "", algorithm="sha256").digest()
    return Fernet(base64.urlsafe_b64encode(key))


@transaction.atomic
def set_bank_details(employee_id: UUID, *, bank: str, account_number: str) -> None:
    employee = Employee.objects.select_for_update().get(pk=employee_id, is_void=False)
    employee.bank_details = (
        cipher()
        .encrypt(json.dumps({"bank": bank, "account_number": account_number}).encode())
        .decode()
    )
    employee.save()
    record("bank_details_updated", "hr.employee", employee.pk)


def export_bank(month: date) -> HttpResponse:
    rows = []
    for slip in (
        Payslip.objects.filter(
            month=month.replace(day=1),
            status=Payslip.Status.LOCKED,
            net__gt=0,
            is_void=False,
        )
        .select_related("employee__person")
        .order_by("employee__code")
    ):
        employee = slip.employee
        try:
            details = json.loads(cipher().decrypt(employee.bank_details.encode()))
        except (InvalidToken, ValueError) as exc:
            raise ValidationError(_("One or more payslips have no readable bank details.")) from exc
        person = employee.person
        rows.append(
            {
                "employee_code": employee.code,
                "name": f"{person.first_name} {person.last_name}",
                "bank": details["bank"],
                "account_number": details["account_number"],
                "amount_paisa": slip.net,
            }
        )
    record(
        "read_sensitive", "hr.bank_export", after={"month": month.isoformat(), "count": len(rows)}
    )
    return csv_response(f"payroll-{month:%Y-%m}", BANK_COLUMNS, rows)
