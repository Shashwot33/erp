import base64
import secrets
from datetime import timedelta
from typing import Any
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
from packs.school.identity.names import address_part, mailbox_alias
from packs.school.students.models import StudentProfile

DOMAIN_KEY = "school-email-domain"
POLICY_KEY = "school-mailbox-policy"
DEFAULT_STUDENT_ALIAS = "{first}.{last}{student_id_suffix}"
DEFAULT_STAFF_ALIAS = "{first}.{last}"


def enabled() -> bool:
    return not FeatureFlag.objects.filter(code="identity", enabled=False, is_void=False).exists()


def cipher() -> Fernet:
    key = salted_hmac("sansar.school.mailbox-credential", "", algorithm="sha256").digest()
    return Fernet(base64.urlsafe_b64encode(key))


def save_setting(key: str, value: Any) -> None:
    setting, created = TenantSetting.objects.select_for_update().get_or_create(
        key=key, defaults={"value": value}
    )
    if not created and setting.value != value:
        setting.value = value
        setting.save()


@transaction.atomic
def configure_domain(
    domain: str,
    *,
    student_alias: str | None = None,
    staff_alias: str | None = None,
    transliterate: bool | None = None,
    suspension_grace_days: int | None = None,
) -> str:
    domain = domain.strip().lower()
    DomainNameValidator(accept_idna=False)(domain)
    if len(domain) > 185 or domain.endswith("."):
        raise ValidationError(_("Enter a valid school email domain."))
    save_setting(DOMAIN_KEY, domain)
    if (
        student_alias is not None
        or staff_alias is not None
        or transliterate is not None
        or suspension_grace_days is not None
    ):
        previous = mailbox_policy()
        student_alias = (
            student_alias if student_alias is not None else str(previous["student_alias"])
        )
        staff_alias = staff_alias if staff_alias is not None else str(previous["staff_alias"])
        mailbox_alias(student_alias, first="x" * 22, last="y" * 22, student_id_suffix=".12345678")
        mailbox_alias(staff_alias, first="x" * 22, last="y" * 22, student_id_suffix="")
        save_setting(
            POLICY_KEY,
            {
                "student_alias": student_alias,
                "staff_alias": staff_alias,
                "suspension_grace_days": previous["suspension_grace_days"]
                if suspension_grace_days is None
                else suspension_grace_days,
                "transliterate": previous["transliterate"]
                if transliterate is None
                else transliterate,
            },
        )
    return domain


def enqueue_for_person(person_id: UUID) -> None:
    enqueue(Person.objects.get(pk=person_id, is_void=False))


def mailbox_policy() -> dict[str, str | bool | int]:
    defaults: dict[str, str | bool | int] = {
        "student_alias": DEFAULT_STUDENT_ALIAS,
        "staff_alias": DEFAULT_STAFF_ALIAS,
        "transliterate": True,
        "suspension_grace_days": 0,
    }
    saved = (
        TenantSetting.objects.filter(key=POLICY_KEY, is_void=False)
        .values_list("value", flat=True)
        .first()
    )
    if isinstance(saved, dict):
        for key in ("student_alias", "staff_alias"):
            if isinstance(saved.get(key), str):
                defaults[key] = saved[key]
        grace = saved.get("suspension_grace_days")
        if type(grace) is int and 0 <= grace <= 365:
            defaults["suspension_grace_days"] = grace
        if isinstance(saved.get("transliterate"), bool):
            defaults["transliterate"] = saved["transliterate"]
    return defaults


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
    policy = mailbox_policy()
    transliterate = bool(policy["transliterate"])
    first = address_part(
        person.first_name or person.first_name_ne, "first", transliterate=transliterate
    )
    last = address_part(
        person.last_name or person.last_name_ne, "last", transliterate=transliterate
    )
    student = StudentProfile.objects.filter(person=person, is_void=False).first()
    suffix = ""
    if student:
        suffix = address_part(student.number.rsplit("-", 1)[-1], "1")[:8]
        if suffix.isdigit():
            suffix = str(int(suffix))
    alias = mailbox_alias(
        str(policy["student_alias"] if student else policy["staff_alias"]),
        first=first,
        last=last,
        student_id_suffix=f".{suffix}" if suffix else "",
    )
    domain = config.value
    number = 1
    address = f"{alias}@{domain}"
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
    mailbox.pending_action = ""
    mailbox.process_after = timezone.now() + timedelta(
        days=int(mailbox_policy()["suspension_grace_days"])
    )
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
def request_account_action(mailbox_id: UUID, action: str) -> None:
    mailbox = Mailbox.objects.select_for_update().get(pk=mailbox_id, is_void=False)
    if mailbox.status == Mailbox.Status.PENDING and mailbox.pending_action == action:
        return
    required_status = {"restore": Mailbox.Status.SUSPENDED, "reset": Mailbox.Status.CREATED}
    if action not in required_status or mailbox.status != required_status[action]:
        raise ValidationError(_("This mailbox is unavailable for the requested action."))
    if action == "restore" and not (
        StudentProfile.objects.filter(
            person_id=mailbox.person_id, status=StudentProfile.Status.ACTIVE, is_void=False
        ).exists()
        or Employee.objects.filter(person_id=mailbox.person_id, is_void=False).exists()
    ):
        raise ValidationError(_("Restore requires an active student or staff record."))
    mailbox.pending_action = action
    mailbox.suspend_requested = False
    mailbox.process_after = None
    mailbox.credential_envelope = ""
    mailbox.credential_expires_at = None
    mailbox.status = Mailbox.Status.PENDING
    mailbox.save()


@transaction.atomic
def process(mailbox_id: UUID) -> str:
    mailbox = Mailbox.objects.select_for_update().get(pk=mailbox_id, is_void=False)
    if mailbox.status != Mailbox.Status.PENDING or (
        mailbox.process_after is not None and mailbox.process_after > timezone.now()
    ):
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
            if mailbox.pending_action == "reset":
                provider.reset_password(mailbox, password)
            elif mailbox.pending_action == "restore":
                provider.restore(mailbox, password)
            else:
                provider.provision(mailbox, password)
            mailbox.credential_envelope = cipher().encrypt(password.encode()).decode()
            mailbox.credential_expires_at = timezone.now() + timedelta(hours=24)
            mailbox.status = Mailbox.Status.CREATED
        mailbox.pending_action = ""
        mailbox.process_after = None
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
