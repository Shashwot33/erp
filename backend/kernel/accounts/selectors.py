from uuid import UUID

from django.db.models import QuerySet
from django.utils import timezone

from kernel.accounts.models import DeviceSession, Membership, User


def find_member(identifier: str) -> Membership | None:
    lookup = {"user__email": identifier} if "@" in identifier else {"user__phone": identifier}
    return (
        Membership.objects.filter(is_void=False, user__is_active=True, **lookup)
        .select_related("user")
        .first()
    )


def member_for_user(user: User) -> Membership | None:
    return Membership.objects.filter(user=user, is_void=False).first()


def active_sessions(user_id: UUID) -> QuerySet[DeviceSession]:
    return DeviceSession.objects.filter(
        user_id=user_id, is_void=False, expires_at__gt=timezone.now()
    ).order_by("-created_at")


def members() -> QuerySet[Membership]:
    return Membership.objects.filter(is_void=False).select_related("user").order_by("id")
