from collections.abc import Iterator
from typing import Any, cast

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import URLPattern, URLResolver, get_resolver
from django.utils import timezone
from kernel.accounts.models import Membership
from kernel.tenancy.context import tenant_scope
from kernel.tenancy.models import FeatureFlag, Tenant
from packs.school.academics.models import AcademicYear
from packs.school.pilot.imports import run_import
from packs.school.pilot.models import OpeningBalance
from packs.school.students.services import register_student
from shared.finance.models import Account
from shared.hr.models import Employee
from test_finance import setup_finance
from test_kernel import PASSWORD, add_member, authenticate, tenant_client
from test_school_sis import setup_school

pytestmark = pytest.mark.django_db


def endpoints(patterns: list[Any]) -> Iterator[URLPattern]:
    for pattern in patterns:
        if isinstance(pattern, URLResolver):
            yield from endpoints(pattern.url_patterns)
        else:
            yield pattern


def test_api_endpoints_declare_permission_codes() -> None:
    exceptions = {"schema", "docs"}
    missing = [
        pattern.name
        for pattern in endpoints(get_resolver().url_patterns)
        if pattern.name not in exceptions
        and not (
            getattr(getattr(pattern.callback, "cls", None), "permission_code", None)
            and getattr(getattr(pattern.callback, "cls", None), "permission_classes", None)
        )
    ]
    assert not missing


@override_settings(ONBOARDING_CONTROL_TENANT="platform-control")
def test_onboarding_and_tenant_feature_flags() -> None:
    control = Tenant.objects.create(slug="platform-control", name="Control")
    other = Tenant.objects.create(slug="other-school", name="Other")
    add_member(control, "platform@example.test", role="super_admin")
    add_member(other, "other@example.test", role="super_admin")
    body = {
        "slug": "pilot-school",
        "name": "Pilot school",
        "plan": "pilot",
        "features": ["attendance"],
        "owner_email": "pilot-owner@example.test",
        "owner_name": "Pilot owner",
        "owner_password": PASSWORD,
        "academic_year": {
            "name": "Pilot year",
            "starts_on": "2026-01-01",
            "ends_on": "2026-12-31",
            "calendar": "AD",
            "active": True,
        },
        "grade_policy": {
            "code": "example",
            "name": "Example",
            "score_mode": "percentage",
            "rank_method": "dense",
            "bands": [{"minimum": 0, "maximum": 10000, "grade": "E", "points": 0}],
        },
        "fee_heads": [{"name": "Tuition", "amount": 100000}],
        "sms_credit": 10,
    }
    outsider = tenant_client(other)
    authenticate(outsider, "other@example.test")
    assert outsider.post("/api/v1/pilot/onboard/", body, format="json").status_code == 403

    admin = tenant_client(control)
    authenticate(admin, "platform@example.test")
    response = admin.post("/api/v1/pilot/onboard/", body, format="json")
    assert response.status_code == 201, response.content
    pilot = Tenant.objects.get(slug="pilot-school")
    with tenant_scope(pilot.pk):
        assert AcademicYear.objects.get().name == "Pilot year"
        assert Membership.objects.get().user.email == "pilot-owner@example.test"
        assert FeatureFlag.objects.get(code="attendance").enabled
        assert not FeatureFlag.objects.get(code="fees").enabled
    assert tenant_client(pilot).get("/api/v1/school/fees/bills/").status_code == 404
    assert outsider.get("/api/v1/school/fees/bills/").status_code != 404


def test_import_previews_rolls_back_errors_and_exports_excel() -> None:
    pilot = Tenant.objects.create(slug="import-school", name="Import school")
    add_member(pilot, "import@example.test", role="owner")
    client = tenant_client(pilot)
    authenticate(client, "import@example.test")
    endpoint = "/api/v1/pilot/imports/"
    response = client.get(endpoint + "staff/template/?file_type=xlsx")
    assert response.status_code == 200, response.content
    assert response.content.startswith(b"PK")
    header = b"first_name,last_name,employee_code\n"
    valid = b"Demo,Person,STAFF1\n"

    def upload(records: bytes, *, dry_run: bool) -> dict[str, Any]:
        response = client.post(
            endpoint,
            {
                "kind": "staff",
                "dry_run": str(dry_run).lower(),
                "file": SimpleUploadedFile("demo.csv", header + records),
            },
            format="multipart",
        )
        assert response.status_code == 200, response.content
        return cast(dict[str, Any], response.json())

    assert upload(valid, dry_run=True)["applied"] == 0
    failed = upload(valid + b"Missing,Code,\n", dry_run=False)
    assert failed["applied"] == 0
    assert failed["errors"][0]["row"] == 3
    with tenant_scope(pilot.pk):
        assert not Employee.objects.exists()
    assert upload(valid, dry_run=False)["applied"] == 1
    with tenant_scope(pilot.pk):
        assert Employee.objects.get().code == "STAFF1"


def test_opening_balance_posts_once_and_cannot_reference_another_school() -> None:
    pilot = Tenant.objects.create(slug="opening-pilot", name="Opening pilot")
    other = Tenant.objects.create(slug="opening-other", name="Opening other")
    with tenant_scope(pilot.pk):
        setup_finance()
        year, _, section, _ = setup_school()
        register_student(
            {"first_name": "Opening", "last_name": "Student"},
            year_id=year.pk,
            section_id=section.pk,
            number="OPEN-PILOT",
        )
        Account.objects.create(code="equity", name="Opening equity", kind=Account.Kind.EQUITY)
        records = (
            "student_number,reference,paisa,date,equity_account\n"
            f"OPEN-PILOT,opening-1,5000,{timezone.localdate().isoformat()},equity\n"
        ).encode()
        for _ in range(2):
            report = run_import(
                SimpleUploadedFile("opening.csv", records), kind="opening_balances", dry_run=False
            )
            assert not report["errors"]
        balance = OpeningBalance.objects.get()
        assert set(balance.entry.lines.values_list("debit", "credit")) == {(5000, 0), (0, 5000)}
    with tenant_scope(other.pk):
        assert not OpeningBalance.objects.exists()
        rejected = run_import(
            SimpleUploadedFile("opening.csv", records), kind="opening_balances", dry_run=False
        )
        assert rejected["applied"] == 0
        assert rejected["errors"][0]["row"] == 2
