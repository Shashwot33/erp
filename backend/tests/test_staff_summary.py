import pytest
from django.utils import timezone
from kernel.audit.models import AuditEvent
from kernel.people.services import create_person
from kernel.rbac.services import assign_role, create_role
from kernel.tenancy.context import tenant_scope
from kernel.tenancy.models import Tenant
from shared.hr.models import AttendanceLog, Employee, Payslip
from test_kernel import add_member, authenticate, tenant_client


@pytest.mark.django_db
def test_staff_summary_requires_independent_grants_and_audits_reads() -> None:
    school = Tenant.objects.create(slug="summary-school", name="School")
    other = Tenant.objects.create(slug="summary-other", name="Other")
    admin_email = "summary-admin@example.test"
    viewer_email = "summary-viewer@example.test"
    outside_email = "summary-outside@example.test"
    add_member(school, admin_email, role="admin")
    viewer = add_member(school, viewer_email)
    add_member(other, outside_email, role="admin")
    with tenant_scope(school.pk):
        role = create_role("Directory Reader", "directory-reader", {"people.read": None})
        assign_role(viewer.pk, role.pk)
        person = create_person({"first_name": "Example", "last_name": "Staff"})
        employee = Employee.objects.create(person=person, code="summary-example")
        AttendanceLog.objects.create(
            employee=employee,
            recorded_at=timezone.now(),
            source="manual",
            direction="in",
            external_key="staff-summary-check-in",
        )
        first_day = timezone.localdate().replace(day=1)
        slip = Payslip.objects.create(
            employee=employee,
            month=first_day,
            gross=12500000,
            deductions=2500000,
            net=10000000,
        )
    root = f"/api/v1/school/records/staff/{person.pk}/"
    admin = tenant_client(school)
    authenticate(admin, admin_email)
    response = admin.get(root)
    assert response.status_code == 200, response.content
    assert response.json()["staff_attendance"][0]["direction"] == "in"
    assert "staff_payroll" not in response.json()
    with tenant_scope(school.pk):
        slip.status = Payslip.Status.LOCKED
        slip.save()
    data = admin.get(root).json()
    assert data["staff_payroll"] == {
        "month": first_day.isoformat(),
        "gross": "12500000",
        "deductions": "2500000",
        "net": "10000000",
    }

    reader = tenant_client(school)
    authenticate(reader, viewer_email)
    response = reader.get(root)
    assert response.status_code == 200
    assert "staff_attendance" not in response.json()
    assert "staff_payroll" not in response.json()

    outside = tenant_client(other)
    authenticate(outside, outside_email)
    assert outside.get(root).status_code == 404
    with tenant_scope(school.pk):
        for category in ("hr.staff_attendance", "hr.staff_payroll"):
            assert (
                AuditEvent.objects.filter(
                    object_id=person.pk, action="read_sensitive", object_type=category
                ).count()
                == 2
            )
