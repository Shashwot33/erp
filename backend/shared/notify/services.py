from collections.abc import Collection
from datetime import datetime, timedelta
from string import Template as TextTemplate
from typing import Literal, TypedDict, cast
from uuid import UUID, uuid4

from django.conf import settings
from django.core import signing
from django.core.exceptions import ValidationError
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _
from kernel.accounts.models import Membership, User
from kernel.tenancy.context import tenant_id

from shared.finance.services import checked_paisa
from shared.notify.adapters import sms_adapter
from shared.notify.models import (
    Channel,
    DeliveryAttempt,
    InboxPreference,
    Message,
    SmsCredit,
    SmsUsage,
    Template,
    UserPreference,
)
from shared.notify.selectors import sent_in_app_for, unread_in_app_for

MAX_ATTEMPTS = 5
UNDO_SALT = "notify.inbox.bulk-undo"
UNDO_MAX_AGE = 600
InboxStateField = Literal["read_at", "archived_at"]


@transaction.atomic
def save_inbox_preference(user: User, query: str) -> str:
    preference, created = InboxPreference.objects.select_for_update().get_or_create(
        user=user, defaults={"query": query}
    )
    if not created and preference.query != query:
        preference.query = query
        preference.save()
    return preference.query


class InboxStateChange(TypedDict):
    id: str
    previous: str | None
    version: int


class InboxUndoScope(TypedDict):
    user_id: str
    tenant_id: str


class InboxUndoPayload(InboxUndoScope):
    field: InboxStateField
    changes: list[InboxStateChange]


class InboxReadAllUndoPayload(InboxUndoScope):
    batch_id: str


class InboxUndoConflict(Exception):
    pass


def lock_in_app_messages(user: User, message_ids: Collection[UUID]) -> list[Message]:
    targets = set(message_ids)
    messages = list(
        sent_in_app_for(user).filter(pk__in=targets).select_for_update(of=("self",)).order_by("pk")
    )
    if len(messages) != len(targets):
        raise Message.DoesNotExist
    return messages


@transaction.atomic
def change_in_app_state(
    user: User, message_ids: Collection[UUID], *, field: InboxStateField, enabled: bool
) -> tuple[list[Message], list[InboxStateChange]]:
    messages = lock_in_app_messages(user, message_ids)
    timestamp = timezone.now() if enabled else None
    changes: list[InboxStateChange] = []
    for message in messages:
        previous: datetime | None = getattr(message, field)
        if enabled != (previous is not None):
            setattr(message, field, timestamp)
            message.read_all_batch = None
            message.save()
            changes.append(
                {
                    "id": str(message.pk),
                    "previous": previous.isoformat() if previous is not None else None,
                    "version": message.version,
                }
            )
    return messages, changes


def sign_in_app_undo(user: User, field: InboxStateField, changes: list[InboxStateChange]) -> str:
    payload: InboxUndoPayload = {
        "user_id": str(user.pk),
        "tenant_id": str(tenant_id()),
        "field": field,
        "changes": changes,
    }
    return signing.dumps(payload, salt=UNDO_SALT, compress=True)


@transaction.atomic
def undo_in_app_change(user: User, token: str) -> None:
    try:
        payload: InboxUndoPayload | InboxReadAllUndoPayload = signing.loads(
            token, salt=UNDO_SALT, max_age=UNDO_MAX_AGE
        )
    except signing.BadSignature as exc:
        raise ValidationError(_("This notification change can no longer be undone.")) from exc
    if payload["user_id"] != str(user.pk) or payload["tenant_id"] != str(tenant_id()):
        raise Message.DoesNotExist
    if "batch_id" in payload:
        batch_id = UUID(cast(InboxReadAllUndoPayload, payload)["batch_id"])
        batch_messages = (
            sent_in_app_for(user)
            .filter(read_all_batch=batch_id)
            .select_for_update(of=("self",))
            .order_by("pk")
        )
        for message in batch_messages:
            message.read_at = None
            message.read_all_batch = None
            message.save()
        return
    field = payload["field"]
    changes = {UUID(change["id"]): change for change in payload["changes"]}
    messages = lock_in_app_messages(user, changes.keys())
    for message in messages:
        change = changes[message.pk]
        previous = datetime.fromisoformat(change["previous"]) if change["previous"] else None
        if message.version == change["version"] + 1 and getattr(message, field) == previous:
            continue
        if message.version != change["version"]:
            raise InboxUndoConflict
        setattr(message, field, previous)
        message.read_all_batch = None
        message.save()


@transaction.atomic
def mark_all_in_app_read(user: User, *, with_undo: bool = False) -> str | None:
    unread = unread_in_app_for(user).select_for_update(of=("self",)).order_by("pk")
    if not unread:
        return None
    batch = uuid4() if with_undo else None
    read_at = timezone.now()
    for message in unread:
        message.read_at = read_at
        message.read_all_batch = batch
        message.save()
    if batch is None:
        return None
    payload: InboxReadAllUndoPayload = {
        "user_id": str(user.pk),
        "tenant_id": str(tenant_id()),
        "batch_id": str(batch),
    }
    return signing.dumps(payload, salt=UNDO_SALT)


def interpolate(text: str, values: dict[str, str]) -> str:
    try:
        return TextTemplate(text).substitute(values)
    except (KeyError, ValueError) as exc:
        raise ValidationError(
            _("The notification template has invalid or missing values.")
        ) from exc


@transaction.atomic
def add_sms_credit(amount: int, reason: str) -> SmsCredit:
    if amount <= 0:
        raise ValidationError(_("SMS credit must be positive."))
    credit, _created = SmsCredit.objects.select_for_update().get_or_create()
    credit.balance = checked_paisa(credit.balance + amount)
    credit.save()
    SmsUsage.objects.create(credit=credit, delta=amount, reason=reason)
    return credit


@transaction.atomic
def enqueue(
    template: Template,
    *,
    key: str,
    destination: str,
    values: dict[str, str],
    user_id: UUID | None = None,
    countdown: int = 0,
) -> Message:
    from shared.notify.tasks import deliver_message

    if template.is_void:
        raise ValidationError(_("Choose an active notification template."))
    if (
        user_id is not None
        and not Membership.objects.filter(
            user_id=user_id, is_void=False, user__is_active=True
        ).exists()
    ):
        raise ValidationError(_("Choose an active tenant member."))
    if template.channel == Channel.IN_APP and user_id is None:
        raise ValidationError(_("In-app messages require a tenant member."))
    subject = interpolate(template.subject, values)
    body = interpolate(template.body, values)
    if len(subject) > 200 or "\n" in subject or "\r" in subject or len(body) > 10000:
        raise ValidationError(_("The rendered notification exceeds the supported format."))
    message, created = Message.objects.get_or_create(
        key=key,
        defaults={
            "template": template,
            "user_id": user_id,
            "destination": destination,
            "subject": subject,
            "body": body,
        },
    )
    if created:
        transaction.on_commit(
            lambda: deliver_message.apply_async(
                args=[str(message.tenant_id), str(message.pk)],
                countdown=countdown,
            ),
            robust=True,
        )
    return message


def enqueue_in_app(code: str, *, key: str, user_id: UUID, values: dict[str, str]) -> None:
    if not Membership.objects.filter(user_id=user_id, is_void=False, user__is_active=True).exists():
        return
    if UserPreference.objects.filter(
        user_id=user_id, channel=Channel.IN_APP, enabled=False, is_void=False
    ).exists():
        return
    template = (
        Template.objects.filter(code=code, channel=Channel.IN_APP, is_void=False)
        .order_by("language")
        .first()
    )
    if template is not None:
        enqueue(template, key=key, destination="", values=values, user_id=user_id)


def enqueue_bulk(
    template: Template,
    recipients: list[dict[str, str]],
    batch: str,
    *,
    messages_per_second: int = 2,
) -> list[Message]:
    if not 1 <= messages_per_second <= 20 or len(recipients) > 5000:
        raise ValidationError(_("Choose a supported bulk size and send rate."))
    return [
        enqueue(
            template,
            key=f"{batch}:{index}",
            destination=recipient["destination"],
            values=recipient,
            countdown=index // messages_per_second,
        )
        for index, recipient in enumerate(recipients)
    ]


@transaction.atomic
def deliver(message_id: UUID) -> bool:
    message = Message.objects.select_for_update().select_related("template").get(pk=message_id)
    if message.status in {"sent", "skipped", "failed"} or message.is_void:
        return True
    channel = message.template.channel
    if (
        message.user_id
        and UserPreference.objects.filter(
            user_id=message.user_id, channel=channel, enabled=False, is_void=False
        ).exists()
    ):
        message.status = "skipped"
        message.save()
        return True
    if message.attempts and message.updated_at > timezone.now() - timedelta(seconds=2):
        return False
    message.attempts += 1
    reference = ""
    outcome = "sent"
    try:
        if channel == Channel.SMS:
            credit = SmsCredit.objects.select_for_update().filter(is_void=False).first()
            if credit is None or credit.balance == 0:
                raise RuntimeError("Insufficient SMS credit.")
            reference = sms_adapter().send(
                message.destination, message.body, f"{message.tenant_id}:{message.key}"
            )
            credit.balance -= 1
            credit.save()
            SmsUsage.objects.create(credit=credit, message=message, delta=-1, reason="delivery")
        elif channel == Channel.EMAIL:
            send_mail(
                message.subject, message.body, settings.DEFAULT_FROM_EMAIL, [message.destination]
            )
        elif channel == Channel.PUSH:
            raise NotImplementedError("Push delivery is configured by the portal.")
    except (OSError, RuntimeError, NotImplementedError, ValueError):
        outcome = "retry" if message.attempts < MAX_ATTEMPTS else "failed"
    message.status = "pending" if outcome == "retry" else outcome
    if outcome == "sent":
        message.sent_at = timezone.now()
    message.save()
    DeliveryAttempt.objects.create(
        message=message, attempt=message.attempts, status=outcome, reference=reference
    )
    return outcome != "retry"


@transaction.atomic
def set_delivery_preferences(user_id: UUID, *, sms: bool, email: bool) -> None:
    Membership.objects.select_for_update().get(user_id=user_id, is_void=False)
    for channel, enabled in ((Channel.SMS, sms), (Channel.EMAIL, email)):
        item, created = UserPreference.objects.get_or_create(
            user_id=user_id, channel=channel, defaults={"enabled": enabled}
        )
        if item.is_void:
            raise ValidationError(_("This notification preference is closed."))
        if not created and item.enabled != enabled:
            item.enabled = enabled
            item.save()
