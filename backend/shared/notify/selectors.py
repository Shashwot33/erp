from typing import TypedDict
from uuid import UUID

from django.db.models import QuerySet
from kernel.accounts.models import User

from shared.notify.models import Channel, InboxPreference, Message, UserPreference


def inbox_preference(user: User) -> str | None:
    return (
        InboxPreference.objects.filter(user=user, is_void=False)
        .values_list("query", flat=True)
        .first()
    )


def sent_in_app_for(user: User) -> QuerySet[Message]:
    return Message.objects.filter(
        user=user, template__channel=Channel.IN_APP, status="sent", is_void=False
    )


def active_in_app_for(user: User) -> QuerySet[Message]:
    return sent_in_app_for(user).filter(archived_at__isnull=True)


def unread_in_app_for(user: User) -> QuerySet[Message]:
    return active_in_app_for(user).filter(read_at__isnull=True)


class DeliveryPreferences(TypedDict):
    sms: bool
    email: bool


def delivery_preferences(user_id: UUID) -> DeliveryPreferences:
    stored = dict(
        UserPreference.objects.filter(
            user_id=user_id, channel__in=(Channel.SMS, Channel.EMAIL), is_void=False
        ).values_list("channel", "enabled")
    )
    return {"sms": stored.get(Channel.SMS, True), "email": stored.get(Channel.EMAIL, True)}
