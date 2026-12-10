import pytest
from config.tasks import drain_outbox
from kernel.events.catalogue import EventKind
from kernel.events.models import OutboxEvent
from kernel.people.models import District, PersonAddress, Province
from kernel.people.services import create_person
from kernel.tenancy.context import tenant_scope
from kernel.tenancy.models import FeatureFlag, Tenant, TenantSetting
from packs.school.fees.models import FeeAssignment, FeeStructure
from packs.school.identity.models import Mailbox
from packs.school.identity.services import configure_domain
from packs.school.students.onboarding import FEATURE
from packs.school.students.services import link_guardian, register_student
from packs.school.transport.models import Rider, RiderProposal
from packs.school.transport.services import PROPOSAL_SETTINGS, assign_rider, register_bus
from packs.school.wallet.models import WalletCard
from shared.notify.models import Channel, Message, Template
from test_kernel import add_member, authenticate, tenant_client
from test_school_sis import setup_school


@pytest.mark.django_db
def test_student_admission_provisions_configured_services_once_for_its_school() -> None:
    school = Tenant.objects.create(slug="admission-events", name="Admissions")
    other = Tenant.objects.create(slug="admission-other", name="Other")
    parent = add_member(school, "admit-parent@example.test", role="parent")
    admin = add_member(school, "admit-admin@example.test", role="admin")
    province, _ = Province.objects.get_or_create(code=1, defaults={"name": "Example"})
    district = District.objects.create(name="Example District", province=province)
    with tenant_scope(school.pk):
        year, _, section, _ = setup_school()
        FeatureFlag.objects.create(code=FEATURE, enabled=True)
        FeatureFlag.objects.create(code="wallet", enabled=True)
        FeatureFlag.objects.create(code="school-transport", enabled=True)
        bus = register_bus("example", "Example Bus", admin.pk)
        TenantSetting.objects.create(
            key=PROPOSAL_SETTINGS,
            value=[
                {
                    "district_id": district.pk,
                    "municipality": "Example Municipality",
                    "ward": 3,
                    "bus_code": bus.code,
                    "stop": "Example Stop",
                }
            ],
        )
        TenantSetting.objects.create(key="school-wallet", value={"paisa_per_token": 100})
        configure_domain("example.test")
        plan = FeeStructure.objects.create(year=year, classroom=section.classroom, name="Plan")
        Template.objects.create(
            code="guardian-welcome", channel=Channel.IN_APP, language="en", body="Welcome"
        )
        student = register_student(
            {"first_name": "Maya", "last_name": "Shah"}, year_id=year.pk, section_id=section.pk
        )
        PersonAddress.objects.create(
            person_id=student.person_id, district=district, palika="example municipality", ward=3
        )
        guardian = create_person({"first_name": "Guardian", "last_name": "Shah"})
        link_guardian(student.pk, guardian.pk, parent.pk, primary=True)
        enrollment = student.enrollments.get()
        event = OutboxEvent.objects.get(kind=EventKind.STUDENT_ADMITTED, aggregate_id=enrollment.pk)
        assert event.delivered_at is None
        assert not WalletCard.objects.exists()
        assert not FeeAssignment.objects.exists()
        assert not Message.objects.exists()

    admin_client = tenant_client(school)
    authenticate(admin_client, "admit-admin@example.test")
    parent_client = tenant_client(school)
    authenticate(parent_client, "admit-parent@example.test")
    record_path = f"/api/v1/school/students/{student.pk}/record/"
    assert admin_client.get(record_path).json()["onboarding_status"] == "pending"
    assert parent_client.get(record_path).json()["onboarding_status"] is None

    assert drain_outbox(str(other.pk)) == 0
    assert drain_outbox(str(school.pk)) == 1
    assert drain_outbox(str(school.pk)) == 0
    staff_record = admin_client.get(record_path).json()
    assert staff_record["onboarding_status"] == "processed"
    assert staff_record["transport_proposal"] == {"bus": "Example Bus", "stop": "Example Stop"}
    assert parent_client.get(record_path).json()["transport_proposal"] is None
    with tenant_scope(school.pk):
        assert Mailbox.objects.filter(person_id=student.person_id).count() == 1
        card = WalletCard.objects.get(wallet__student=student)
        assert card.wallet.balance_tokens == 0
        assert FeeAssignment.objects.filter(student=student, structure=plan).count() == 1
        assert (
            Message.objects.filter(
                user_id=parent.user_id, key=f"{event.pk}:{parent.user_id}"
            ).count()
            == 1
        )
    with tenant_scope(other.pk):
        assert not WalletCard.objects.exists()
        assert not FeeAssignment.objects.exists()
        assert not Message.objects.exists()
        assert not RiderProposal.objects.exists()
    with tenant_scope(school.pk):
        assert RiderProposal.objects.filter(student=student, bus=bus).count() == 1
        assert not Rider.objects.filter(student=student).exists()
        assign_rider(bus.pk, student.pk, "Example Stop")
    assert admin_client.get(record_path).json()["transport_proposal"] is None
