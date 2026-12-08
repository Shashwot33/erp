import pytest
from django.db import IntegrityError, connection, transaction
from kernel.audit.services import record
from kernel.tenancy.context import tenant_scope
from kernel.tenancy.models import Tenant


@pytest.mark.django_db
@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE audit_auditevent SET action = 'changed' WHERE tenant_id = %s",
        "DELETE FROM audit_auditevent WHERE tenant_id = %s",
    ],
)
def test_raw_sql_cannot_change_audit_rows(statement: str) -> None:
    tenant = Tenant.objects.create(name="Audit", slug="audit-sql")
    with tenant_scope(tenant.pk):
        record("test", "test.object")
        with pytest.raises(IntegrityError, match="append-only"), transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute(statement, [tenant.pk])
