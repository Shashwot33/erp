import json
from typing import Any

from django.core.serializers.json import DjangoJSONEncoder
from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver

from kernel.audit.models import AuditEvent
from kernel.audit.services import record
from kernel.tenancy.models import BaseModel

EXCLUDED_MODELS = {"accounts.challenge", "accounts.devicesession", "accounts.ratelimit"}
EXCLUDED_FIELDS = {
    "bank_details",
    "credential_envelope",
    "initial_password_hash",
    "national_id",
    "value",
    "updated_at",
    "version",
    "updated_by",
    "created_by",
    "created_at",
    "tenant",
}


def tracks(instance: object) -> bool:
    return (
        isinstance(instance, BaseModel)
        and not isinstance(instance, AuditEvent)
        and instance._meta.label_lower not in EXCLUDED_MODELS
    )


def snapshot(instance: BaseModel) -> dict[str, Any]:
    values = {
        field.name: field.value_from_object(instance)
        for field in instance._meta.concrete_fields
        if field.name not in EXCLUDED_FIELDS
    }
    return {
        key: json.loads(json.dumps(value, cls=DjangoJSONEncoder)) for key, value in values.items()
    }


@receiver(pre_save, dispatch_uid="kernel.audit.before")
def capture_previous(sender: type[object], instance: object, raw: bool, **kwargs: Any) -> None:
    if not raw and isinstance(instance, BaseModel) and tracks(instance):
        before = None if instance._state.adding else type(instance).objects.get(pk=instance.pk)
        instance.__dict__["_audit_before"] = snapshot(before) if before else {}


@receiver(post_save, dispatch_uid="kernel.audit.after")
def capture_change(
    sender: type[object], instance: object, created: bool, raw: bool, **kwargs: Any
) -> None:
    if raw or not isinstance(instance, BaseModel) or not tracks(instance):
        return
    before = instance.__dict__.pop("_audit_before", {})
    after = snapshot(instance)
    if created:
        record("create", instance._meta.label_lower, instance.pk, after=after)
        return
    changed = {key: value for key, value in after.items() if before.get(key) != value}
    record(
        "void" if instance.is_void else "update",
        instance._meta.label_lower,
        instance.pk,
        before={key: before.get(key) for key in changed},
        after=changed,
    )
