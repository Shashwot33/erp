from __future__ import annotations

import dataclasses
import json
from collections.abc import Callable
from datetime import date, datetime
from functools import wraps
from hashlib import sha256
from inspect import BoundArguments, signature
from typing import ParamSpec, TypeVar, cast
from uuid import UUID

from django.apps import apps
from django.core.exceptions import ValidationError
from django.db import connection, models, transaction
from django.utils.translation import gettext as _
from kernel.tenancy.context import tenant_id

from shared.finance.models import IdempotencyKey

P = ParamSpec("P")
M = TypeVar("M", bound=models.Model)


def _serializable(value: object) -> object:
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return _serializable(dataclasses.asdict(value))
    if isinstance(value, models.Model):
        return {"model": value._meta.label_lower, "id": str(value.pk)}
    if isinstance(value, dict):
        return {str(key): _serializable(item) for key, item in sorted(value.items())}
    if isinstance(value, (list, tuple)):
        return [_serializable(item) for item in value]
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    raise TypeError(f"Unsupported idempotency input type: {type(value).__name__}")


def _fingerprint(arguments: BoundArguments, key_argument: str | None) -> str:
    payload = {key: value for key, value in arguments.arguments.items() if key != key_argument}
    return sha256(json.dumps(_serializable(payload), sort_keys=True).encode()).hexdigest()


def idempotent(
    namespace: str,
    *,
    key_from: Callable[[BoundArguments], str] | None = None,
) -> Callable[[Callable[P, M]], Callable[P, M]]:
    def decorate(function: Callable[P, M]) -> Callable[P, M]:
        function_signature = signature(function)
        key_argument = "key" if "key" in function_signature.parameters else None
        if key_argument is None and key_from is None:
            raise TypeError("An idempotent operation needs a key argument or key extractor.")

        @wraps(function)
        def wrapped(*args: P.args, **kwargs: P.kwargs) -> M:
            bound = function_signature.bind(*args, **kwargs)
            bound.apply_defaults()
            if key_argument:
                raw_key = bound.arguments.get(key_argument)
            else:
                assert key_from is not None
                raw_key = key_from(bound)
            if not isinstance(raw_key, str) or not raw_key or len(raw_key) > 128:
                raise ValidationError(
                    _("A non-empty idempotency key of at most 128 characters is required.")
                )
            active_tenant = tenant_id()
            if active_tenant is None:
                raise ValidationError(_("An active tenant is required."))
            request_hash = _fingerprint(bound, key_argument)
            lock_key = sha256(f"{active_tenant}:{namespace}:{raw_key}".encode()).digest()[:8]
            lock_number = int.from_bytes(lock_key, "big", signed=True)
            with transaction.atomic():
                with connection.cursor() as cursor:
                    cursor.execute("SELECT pg_advisory_xact_lock(%s)", [lock_number])
                existing = (
                    IdempotencyKey.objects.select_for_update()
                    .filter(namespace=namespace, key=raw_key)
                    .first()
                )
                if existing is not None:
                    if existing.request_hash != request_hash:
                        raise ValidationError(
                            _("This idempotency key is already in use for another request.")
                        )
                    if not existing.result_type or existing.result_id is None:
                        raise ValidationError(_("The original idempotent operation has no result."))
                    result_model = apps.get_model(existing.result_type)
                    return cast(M, result_model.objects.get(pk=existing.result_id))

                result = function(*args, **kwargs)
                if not isinstance(result, models.Model) or not isinstance(result.pk, UUID):
                    raise TypeError("Idempotent operations must return a UUID-keyed model.")
                IdempotencyKey.objects.create(
                    namespace=namespace,
                    key=raw_key,
                    request_hash=request_hash,
                    result_type=result._meta.label_lower,
                    result_id=result.pk,
                )
                return result

        return wrapped

    return decorate
