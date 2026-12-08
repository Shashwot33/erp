import pytest
from django.db.models import Sum
from django.test import override_settings
from django.utils import timezone
from kernel.people.services import create_person
from kernel.tenancy.context import tenant_scope
from kernel.tenancy.models import Tenant
from shared.finance.models import Account, DiscountRule
from shared.finance.services import calculate_discount
from shared.hr.models import Employee, SalaryStructure
from shared.hr.services import approve_payslip, generate_payslip, lock_payslip
from shared.notify.models import Channel, DeliveryAttempt, SmsUsage, Template
from shared.notify.services import add_sms_credit, deliver, enqueue
from shared.workflow.models import TaskInbox, WorkflowDefinition
from shared.workflow.services import WorkflowApproval, decide, start_workflow
from test_kernel import add_member, authenticate, tenant_client

pytestmark = pytest.mark.django_db


def test_notification_is_idempotent_and_charges_once() -> None:
    tenant = Tenant.objects.create(slug="notifications", name="Notifications")
    with override_settings(AUTH_FAKE_SMS_ENABLED=True), tenant_scope(tenant.pk):
        template = Template.objects.create(
            code="notice", channel=Channel.SMS, language="en", body="Hello ${name}"
        )
        credit = add_sms_credit(2, "Test credits")
        destination = "+9779800000000"
        values = {"name": "Maya"}
        message = enqueue(template, key="one", destination=destination, values=values)
        assert enqueue(template, key="one", destination=destination, values=values).pk == message.pk
        assert deliver(message.pk)
        assert deliver(message.pk)
        credit.refresh_from_db()
        assert credit.balance == 1
        assert DeliveryAttempt.objects.filter(message=message).count() == 1
        assert SmsUsage.objects.aggregate(total=Sum("delta"))["total"] == 1


def test_workflow_approval_enables_discount() -> None:
    tenant = Tenant.objects.create(slug="approvals", name="Approvals")
    requester = add_member(tenant, "requester@example.test", role="admin")
    approver = add_member(tenant, "approver@example.test", role="owner")
    with tenant_scope(tenant.pk):
        rule = DiscountRule.objects.create(
            name="Verified",
            kind=DiscountRule.Kind.FIXED,
            fixed_paisa=500,
            requires_approval=True,
        )
        WorkflowDefinition.objects.create(
            code="discount-approval",
            label="Discount approval",
            steps=[{"role": "owner", "sla_hours": 24}],
        )
        instance = start_workflow("discount-approval", rule, requester.user)
        assert not WorkflowApproval().approved(rule, instance.pk)
        task = TaskInbox.objects.get(recipient=approver.user)
        assert decide(approver.user, task.pk, approve=True).status == "approved"
        assert (
            calculate_discount(
                1000,
                rule,
                eligible=True,
                approval_id=instance.pk,
                approval_hook=WorkflowApproval(),
            )
            == 500
        )


def test_report_exports_and_permissions() -> None:
    tenant = Tenant.objects.create(slug="reports-test", name="Reports")
    add_member(tenant, "reports@example.test", role="accountant")
    add_member(tenant, "no-reports@example.test")
    client = tenant_client(tenant)
    authenticate(client, "reports@example.test")
    path = "/api/v1/reports/finance-trial-balance/run/"
    assert client.post(path, {"format": "json"}, format="json").status_code == 200
    response = client.post(path, {"format": "csv"}, format="json")
    assert response.content.startswith(b"account__code,account__name")
    response = client.post(path, {"format": "xlsx"}, format="json")
    assert response.content.startswith(b"PK")
    assert (
        client.post(
            "/api/v1/reports/saved/",
            {
                "dataset": "finance-trial-balance",
                "name": "Closing",
            },
            format="json",
        ).status_code
        == 200
    )
    other = tenant_client(tenant)
    authenticate(other, "no-reports@example.test")
    assert other.post(path, {}, format="json").status_code == 403
    assert other.get("/api/v1/reports/saved/").json()["count"] == 0


def test_payroll_posts_once_through_ledger() -> None:
    tenant = Tenant.objects.create(slug="payroll", name="Payroll")
    approver = add_member(tenant, "payroll-approver@example.test", role="owner")
    with tenant_scope(tenant.pk):
        person = create_person({"first_name": "Maya", "last_name": "Shah"})
        employee = Employee.objects.create(person=person, code="emp-1")
        expense = Account.objects.create(code="salary", name="Salary", kind=Account.Kind.EXPENSE)
        payable = Account.objects.create(
            code="payable", name="Payable", kind=Account.Kind.LIABILITY
        )
        today = timezone.localdate()
        SalaryStructure.objects.create(
            employee=employee,
            effective_from=today,
            earnings=[{"paisa": 10000, "label": "Base"}],
            deductions=[{"paisa": 1000, "account": "payable", "label": "Example"}],
            expense_account=expense,
            payable_account=payable,
        )
        slip = generate_payslip(employee.pk, today)
        assert slip.net == 9000
        assert slip.pk == generate_payslip(employee.pk, today).pk
        assert slip.journal_entry is None
        approve_payslip(slip.pk, approver.user)
        slip = lock_payslip(slip.pk)
        journal = slip.journal_entry
        assert journal is not None
        assert sum(line.debit - line.credit for line in journal.lines.all()) == 0
