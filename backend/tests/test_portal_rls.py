import pytest
from django.core.management import call_command
from django.db import connection, transaction
from django.test import override_settings
from django.utils import timezone
from kernel.tenancy.context import tenant_scope
from kernel.tenancy.models import BaseModel, Tenant
from packs.school.academics.models import Subject
from packs.school.homework.models import Homework
from packs.school.notices.models import Notice
from packs.school.portal.models import PushSubscription, Thread, ThreadMessage
from packs.school.students.services import register_student
from test_kernel import add_member
from test_school_sis import setup_school


@pytest.mark.django_db
@override_settings(DEBUG=True)
def test_portal_tables_enforce_row_level_security_between_schools() -> None:
    models: tuple[type[BaseModel], ...] = (
        Notice,
        Homework,
        PushSubscription,
        Thread,
        ThreadMessage,
    )
    schools = [
        Tenant.objects.create(slug=f"portal-rls-{i}", name=f"RLS school {i}") for i in range(2)
    ]
    records = []
    for school in schools:
        user = add_member(school, f"{school.slug}@example.test").user
        with tenant_scope(school.pk):
            year, _, section, _ = setup_school()
            today = timezone.localdate()
            student = register_student(
                {"first_name": "Demo", "last_name": "Student"},
                year_id=year.pk,
                section_id=section.pk,
            )
            subject = Subject.objects.create(name="Example", code="example")
            notice = Notice.objects.create(year=year, title="Notice", published_on=today)
            homework = Homework.objects.create(
                year=year, section=section, subject=subject, title="Homework", due_on=today
            )
            push = PushSubscription.objects.create(
                user=user, endpoint="https://example.test/push", endpoint_hash="demo"
            )
            thread = Thread.objects.create(
                student=student, guardian=user, teacher=user, subject="Demo"
            )
            message = ThreadMessage.objects.create(thread=thread, author=user, body="Hello")
            records.append((notice.pk, homework.pk, push.pk, thread.pk, message.pk))

    call_command("provision_dev_db_role")
    with transaction.atomic(), connection.cursor() as cursor:
        cursor.execute("SET LOCAL ROLE sansar_runtime")
        try:
            for model in models:
                table = connection.ops.quote_name(model._meta.db_table)
                cursor.execute(f"SELECT id FROM {table}")
                assert cursor.fetchall() == []
            for school, expected in zip(schools, records, strict=True):
                with tenant_scope(school.pk):
                    for model, record in zip(models, expected, strict=True):
                        table = connection.ops.quote_name(model._meta.db_table)
                        cursor.execute(f"SELECT id FROM {table}")
                        assert cursor.fetchall() == [(record,)]
        finally:
            cursor.execute("RESET ROLE")
