import base64
import secrets
from datetime import timedelta
from uuid import UUID

from cryptography.fernet import Fernet
from django.core.exceptions import ValidationError
from django.core.validators import DomainNameValidator
from django.db import transaction
from django.utils import timezone
from django.utils.crypto import salted_hmac
from django.utils.translation import gettext as _
from kernel.audit.services import record
from kernel.people.models import Person
from kernel.tenancy.models import FeatureFlag, TenantSetting
from shared.hr.models import Employee

from packs.school.identity.adapters import ProviderUnavailable, provisioner
from packs.school.identity.models import Mailbox
from packs.school.identity.names import address_part
from packs.school.students.models import StudentProfile

DOMAIN_KEY = "school-email-domain"


def enabled() -> bool:
    return not FeatureFlag.objects.filter(code="identity", enabled=False, is_void=False).exists()


def cipher() -> Fernet:
    key = salted_hmac("sansar.school.mailbox-credential", "", algorithm="sha256").digest()
    return Fernet(base64.urlsafe_b64encode(key))


@transaction.atomic
def configure_domain(domain: str) -> str:
    domain = domain.strip().lower()
    DomainNameValidator(accept_idna=False)(domain)
    if len(domain) > 185 or domain.endswith("."):
        raise ValidationError(_("Enter a valid school email domain."))
    TenantSetting.objects.update_or_create(key=DOMAIN_KEY, defaults={"value": domain})
    return domain


@transaction.atomic
def enqueue(person: Person) -> Mailbox | None:
    if not enabled():
        return None
    config = TenantSetting.objects.select_for_update().filter(key=DOMAIN_KEY, is_void=False).first()
    if not config or not isinstance(config.value, str):
        return None
    existing = Mailbox.objects.filter(person=person).first()
    if existing:
        return existing
    first = address_part(person.first_name or person.first_name_ne, "first")
    last = address_part(person.last_name or person.last_name_ne, "last")
    alias = f"{first}.{last}"
    domain = config.value
    number = 1
    student = StudentProfile.objects.filter(person=person).exists()
    address = f"{alias}.1@{domain}" if student else f"{alias}@{domain}"
    while Mailbox.objects.filter(address=address).exists():
        number += 1
        address = f"{alias}.{number}@{domain}"
    return Mailbox.objects.create(
        person=person, address=address, idempotency_key=f"create:{person.pk}"
    )


@transaction.atomic
def request_suspension(person_id: UUID) -> None:
    mailbox = Mailbox.objects.select_for_update().filter(person_id=person_id, is_void=False).first()
    if mailbox is None or mailbox.status == Mailbox.Status.SUSPENDED or mailbox.suspend_requested:
        return
    mailbox.suspend_requested = True
    mailbox.status = Mailbox.Status.PENDING
    mailbox.credential_envelope = ""
    mailbox.credential_expires_at = None
    mailbox.save()


@transaction.atomic
def retry(mailbox_id: UUID) -> None:
    mailbox = Mailbox.objects.select_for_update().get(pk=mailbox_id, is_void=False)
    if mailbox.status == Mailbox.Status.FAILED:
        mailbox.status = Mailbox.Status.PENDING
        mailbox.failure_code = ""
        mailbox.save()


def bulk_enqueue() -> int:
    if not TenantSetting.objects.filter(key=DOMAIN_KEY, is_void=False).exists():
        raise ValidationError(_("Set the school email domain first."))
    students = StudentProfile.objects.filter(
        status=StudentProfile.Status.ACTIVE, is_void=False, person__is_void=False
    ).values_list("person_id", flat=True)
    staff = Employee.objects.filter(is_void=False, person__is_void=False).values_list(
        "person_id", flat=True
    )
    people = Person.objects.filter(mailbox__isnull=True, is_void=False)
    from django.db.models import Q

    count = 0
    for person in people.filter(Q(pk__in=students) | Q(pk__in=staff)).order_by("pk")[:100]:
        if enqueue(person):
            count += 1
    return count


@transaction.atomic
def process(mailbox_id: UUID) -> str:
    mailbox = Mailbox.objects.select_for_update().get(pk=mailbox_id, is_void=False)
    if mailbox.status != Mailbox.Status.PENDING:
        return mailbox.status
    if not mailbox.suspend_requested and not enabled():
        return mailbox.status
    provider = provisioner()
    try:
        if mailbox.suspend_requested:
            provider.suspend(mailbox)
            mailbox.status = Mailbox.Status.SUSPENDED
        else:
            password = secrets.token_urlsafe(24)
            provider.provision(mailbox, password)
            mailbox.credential_envelope = cipher().encrypt(password.encode()).decode()
            mailbox.credential_expires_at = timezone.now() + timedelta(hours=24)
            mailbox.status = Mailbox.Status.CREATED
    except ProviderUnavailable as exc:
        mailbox.status = Mailbox.Status.FAILED
        mailbox.failure_code = str(exc)
    mailbox.save()
    return mailbox.status


@transaction.atomic
def claim_password(mailbox_id: UUID) -> str:
    mailbox = Mailbox.objects.select_for_update().get(pk=mailbox_id, is_void=False)
    if (
        mailbox.status != Mailbox.Status.CREATED
        or not mailbox.credential_envelope
        or mailbox.credential_expires_at is None
        or mailbox.credential_expires_at <= timezone.now()
    ):
        raise ValidationError(_("The initial password is unavailable or has already been claimed."))
    password = cipher().decrypt(mailbox.credential_envelope.encode()).decode()
    mailbox.credential_envelope = ""
    mailbox.credential_expires_at = None
    mailbox.save()
    record("read_sensitive", "school_identity.initial_password", mailbox.pk)
    return password
