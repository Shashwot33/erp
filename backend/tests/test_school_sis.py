from datetime import date
from io import BytesIO

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from kernel.people.services import create_person
from kernel.tenancy.context import tenant_scope
from kernel.tenancy.models import Tenant
from openpyxl import Workbook  # type: ignore[import-untyped]
from packs.school.academics.models import AcademicYear, Section
from packs.school.academics.services import create_class, create_year
from packs.school.students.imports import HEADERS, import_students
from packs.school.students.models import Enrollment, StudentProfile
from packs.school.students.services import (
    link_guardian,
    promote,
    register_student,
    rollback_promotion,
)
from test_kernel import add_member, authenticate, tenant_client

pytestmark = pytest.mark.django_db


def setup_school() -> tuple[AcademicYear, AcademicYear, Section, Section]:
    current = create_year(
        name="Current",
        starts_on=date(2025, 1, 1),
        ends_on=date(2025, 12, 31),
        calendar="AD",
        active=True,
    )
    later = create_year(
        name="Later",
        starts_on=date(2026, 1, 1),
        ends_on=date(2026, 12, 31),
        calendar="AD",
        active=False,
    )
    source = create_class(program="Primary", name="First", order=1, sections=["A"])
    target = create_class(program="Primary", name="Second", order=2, sections=["A"])
    return current, later, source.sections.get(), target.sections.get()


def test_parent_can_only_view_their_linked_student() -> None:
    school = Tenant.objects.create(slug="parent-school", name="Parent test")
    parent = add_member(school, "parent-sis@example.test", role="parent")
    with tenant_scope(school.pk):
        current, _, section, _ = setup_school()
        first = register_student(
            {"first_name": "Sita", "last_name": "Shah"},
            year_id=current.pk,
            section_id=section.pk,
        )
        second = register_student(
            {"first_name": "Maya", "last_name": "Gurung"},
            year_id=current.pk,
            section_id=section.pk,
        )
        guardian = create_person({"first_name": "Rekha", "last_name": "Shah"})
        link_guardian(first.pk, guardian.pk, parent.pk, primary=True)
    client = tenant_client(school)
    authenticate(client, "parent-sis@example.test")
    assert client.get(f"/api/v1/school/students/{first.pk}/").status_code == 200
    assert client.get(f"/api/v1/school/students/{second.pk}/").status_code == 404
    assert client.get("/api/v1/school/students/").json()["count"] == 1


def test_promotion_rollback_keeps_original_enrollment() -> None:
    school = Tenant.objects.create(slug="promotion-school", name="Promotion test")
    with tenant_scope(school.pk):
        current, later, section, target = setup_school()
        person = register_student(
            {"first_name": "Sita", "last_name": "Shah"},
            year_id=current.pk,
            section_id=section.pk,
        )
        batch = promote(
            source_id=current.pk,
            target_id=later.pk,
            section_id=section.pk,
            next_section_id=target.pk,
            excluded=[],
        )
        assert Enrollment.objects.filter(
            student=person, academic_year=later, is_void=False
        ).exists()
        rollback_promotion(batch.pk)
        assert not Enrollment.objects.filter(
            student=person, academic_year=later, is_void=False
        ).exists()
        assert Enrollment.objects.filter(
            student=person, academic_year=current, is_void=False
        ).exists()


def test_excel_student_import_dry_run_writes_no_rows() -> None:
    school = Tenant.objects.create(slug="import-school", name="Import test")
    workbook = Workbook()
    workbook.active.append(list(HEADERS))
    workbook.active.append(["Maya", "Shah", "2012-02-29", "TEST-1"])
    content = BytesIO()
    workbook.save(content)
    with tenant_scope(school.pk):
        current, _, section, _ = setup_school()
        report = import_students(
            SimpleUploadedFile("students.xlsx", content.getvalue()),
            year_id=current.pk,
            section_id=section.pk,
            dry_run=True,
        )
        assert report == {"valid_rows": 1, "created": 0, "errors": [], "dry_run": True}
        assert not StudentProfile.objects.exists()
