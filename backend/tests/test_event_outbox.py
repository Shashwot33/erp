from datetime import timedelta
from unittest.mock import patch
from uuid import uuid4

import pytest
from config.tasks import drain_outbox
from django.core.management import call_command
from django.db import connection, transaction
from django.test import override_settings
from django.utils import timezone
from kernel.events.catalogue import EventKind, EventMessage
from kernel.events.models import OutboxEvent
from kernel.events.selectors import pending_event_ids
from kernel.events.services import deliver, publish
from kernel.tenancy.context import tenant_scope
from kernel.tenancy.models import FeatureFlag, Tenant, TenantSetting
from packs.school.attendance.gate_import import SETTING
from packs.school.attendance.models import AttendanceRecord
from packs.school.gate.models import GateScan
from packs.school.gate.services import scan_card
from packs.school.students.models import Enrollment
from packs.school.wallet.models import Wallet, WalletCard


@pytest.mark.django_db
@override_settings(DEBUG=True, DEV_ROLE_SWITCH=True)
def test_gate_scan_publishes_atomically_and_worker_projects_once() -> None:
    call_command("seed_demo_school")
    school = Tenant.objects.get(slug="demo-school")
    other = Tenant.objects.create(slug="outbox-other", name="Other")
    drain_outbox(str(school.pk))
    with tenant_scope(school.pk):
        FeatureFlag.objects.update_or_create(code=SETTING, defaults={"enabled": True})
        TenantSetting.objects.update_or_create(key=SETTING, defaults={"value": {"cutoff": "08:30"}})
        row = Enrollment.objects.get(student__number="DEMO-001")
        wallet, _ = Wallet.objects.get_or_create(
            student=row.student, defaults={"paisa_per_token": 100}
        )
        card, _ = WalletCard.objects.get_or_create(wallet=wallet)
        request_id = uuid4()
        with pytest.raises(RuntimeError), transaction.atomic():
            scan_card(card.pk, "in", request_id)
            raise RuntimeError("rollback")
        assert not GateScan.objects.filter(request_id=request_id).exists()
        assert not OutboxEvent.objects.filter(kind=EventKind.GATE_SCANNED).exists()

        scan = scan_card(card.pk, "in", request_id)
        assert scan_card(card.pk, "in", request_id).pk == scan.pk
        event = OutboxEvent.objects.get(kind=EventKind.GATE_SCANNED, aggregate_id=scan.pk)
        assert event.schema_version == 1

    assert drain_outbox(str(other.pk)) == 0
    with tenant_scope(other.pk):
        assert not OutboxEvent.objects.filter(pk=event.pk).exists()
        assert not AttendanceRecord.objects.exists()

    assert drain_outbox(str(school.pk)) == 1
    assert drain_outbox(str(school.pk)) == 0
    with tenant_scope(school.pk):
        assert OutboxEvent.objects.get(pk=event.pk).delivered_at is not None
        mark = AttendanceRecord.objects.get(enrollment=row, day=timezone.localdate(scan.created_at))
        assert mark.source == "gate"


@pytest.mark.django_db
def test_failed_consumer_rolls_back_effect_and_remains_replayable() -> None:
    school = Tenant.objects.create(slug="outbox-retry", name="Retry School")
    with tenant_scope(school.pk):
        event = publish(EventKind.GATE_SCANNED, uuid4())

        def fail(message: EventMessage) -> None:
            TenantSetting.objects.create(key="failed-effect", value=str(message.id))
            raise RuntimeError("temporary failure")

        def succeed(message: EventMessage) -> None:
            TenantSetting.objects.create(key="successful-effect", value=str(message.id))

        route = (event.kind, event.schema_version)
        assert not deliver(event.pk, {route: fail})
        event.refresh_from_db()
        assert event.delivered_at is None
        assert event.retry_after is not None
        assert not TenantSetting.objects.filter(key="failed-effect").exists()
        assert pending_event_ids() == []

        later = event.retry_after + timedelta(seconds=1)
        with patch("django.utils.timezone.now", return_value=later):
            assert pending_event_ids() == [event.pk]
            assert deliver(event.pk, {route: succeed})
            assert not deliver(event.pk, {route: succeed})
        assert TenantSetting.objects.filter(key="successful-effect").count() == 1


@pytest.mark.django_db
@override_settings(DEBUG=True)
def test_outbox_rls_hides_records_from_other_tenants_without_the_manager() -> None:
    school = Tenant.objects.create(slug="outbox-visible", name="Visible School")
    other = Tenant.objects.create(slug="outbox-hidden", name="Other School")
    with tenant_scope(school.pk):
        event = publish(EventKind.GATE_SCANNED, uuid4())

    call_command("provision_dev_db_role")
    with transaction.atomic(), connection.cursor() as cursor:
        cursor.execute("SET LOCAL ROLE sansar_runtime")
        try:
            for tenant, expected in ((school, [(event.pk,)]), (other, [])):
                with tenant_scope(tenant.pk):
                    cursor.execute("SELECT id FROM events_outboxevent")
                    assert cursor.fetchall() == expected
        finally:
            cursor.execute("RESET ROLE")
