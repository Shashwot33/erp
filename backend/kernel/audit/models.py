from typing import Any

from django.core.exceptions import PermissionDenied
from django.db import models
from django.utils.translation import gettext_lazy as _

from kernel.tenancy.models import BaseModel


class AuditEvent(BaseModel):
    action = models.CharField(max_length=32)
    object_type = models.CharField(max_length=100)
    object_id = models.UUIDField(null=True)
    before = models.JSONField(default=dict)
    after = models.JSONField(default=dict)
    ip = models.GenericIPAddressField(null=True)
    user_agent = models.CharField(max_length=512, blank=True)

    def save(self, *args: Any, **kwargs: Any) -> None:
        if not self._state.adding:
            raise PermissionDenied(_("Audit events are append-only."))
        super().save(*args, **kwargs)
