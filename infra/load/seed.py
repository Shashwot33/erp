"""Run with manage.py shell in the isolated pilot benchmark database."""

import json
import sys
from importlib import import_module
from pathlib import Path

from django.db import connection
from django.utils import timezone
from kernel.accounts.services import new_session
from kernel.tenancy.context import tenant_scope
from kernel.tenancy.models import Tenant
from packs.school.students.services import register_student
from shared.finance.services import LineInput, draft_invoice, issue_invoice

if not str(connection.settings_dict["NAME"]).startswith("shikshaos_load_"):
    raise RuntimeError("Use a disposable shikshaos_load_ database.")

sys.path.insert(0, str(Path("backend/tests").resolve()))
setup_finance = import_module("test_finance").setup_finance
add_member = import_module("test_kernel").add_member
setup_school = import_module("test_school_sis").setup_school

tenant = Tenant.objects.create(slug="pilot-load", name="Synthetic load fixture")
owner = add_member(tenant, "load-owner@example.test", role="owner")
with tenant_scope(tenant.pk):
    finance = setup_finance()
    day = timezone.localdate()
    invoice = draft_invoice(finance.customer, day, [LineInput(finance.charge.pk, quantity=1000)])
    issue_invoice(invoice.pk)
    year, _, section, _ = setup_school()
    student = register_student(
        {"first_name": "Load", "last_name": "Student"},
        year_id=year.pk,
        section_id=section.pk,
        number="LOAD1",
    )
    token = new_session(owner.user, "Disposable load test", verified_totp=True)["access"]
    print(
        json.dumps(
            {
                "token": token,
                "tenant": tenant.slug,
                "customer": str(finance.customer),
                "method": str(finance.method.pk),
                "invoice": str(invoice.pk),
                "year": str(year.pk),
                "section": str(section.pk),
                "enrollment": str(student.enrollments.get().pk),
                "day": year.starts_on.isoformat(),
            }
        )
    )
