from __future__ import annotations

from typing import Any
from uuid import uuid4

from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.db import models, transaction
from django.utils.translation import gettext_lazy as _

from kernel.tenancy.context import scope, tenant_id


class Tenant(models.Model):
    class Calendar(models.TextChoices):
        BS = "BS", _("Bikram Sambat")
        AD = "AD", _("Gregorian")

    class Status(models.TextChoices):
        ACTIVE = "active", _("Active")
        SUSPENDED = "suspended", _("Suspended")

    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    name = models.CharField(max_length=150)
    slug = models.SlugField(unique=True)
    domain = models.CharField(max_length=253, unique=True, null=True, blank=True)
    plan = models.CharField(max_length=50, default="standard")
    status = models.CharField(max_length=12, choices=Status, default=Status.ACTIVE)
    settings = models.JSONField(default=dict, blank=True)
    fiscal_calendar = models.CharField(max_length=2, choices=Calendar, default=Calendar.BS)
    academic_calendar = models.CharField(max_length=2, choices=Calendar, default=Calendar.BS)
    pan_vat_no = models.CharField(max_length=30, blank=True)
    address = models.TextField(blank=True)
    logo = models.ForeignKey(
        "files.FileAsset", on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    campus_wifi_ips = models.JSONField(default=list, blank=True)
    campus_lat = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    campus_lng = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    geofence_radius_m = models.PositiveIntegerField(default=150)


class TenantQuerySet[T: models.Model](models.QuerySet[T]):
    def delete(self) -> tuple[int, dict[str, int]]:
        raise PermissionDenied(_("Tenant records must be voided."))

    def update(self, **kwargs: Any) -> int:
        raise PermissionDenied(_("Use the record service to update tenant records."))

    def bulk_create(self, *args: Any, **kwargs: Any) -> list[T]:
        raise PermissionDenied(_("Create tenant records through their record service."))


class TenantManager[T: models.Model](models.Manager[T]):
    def get_queryset(self) -> models.QuerySet[T]:
        query: models.QuerySet[T] = TenantQuerySet(self.model, using=self._db)
        key = tenant_id()
        return query.filter(tenant_id=key) if key is not None else query.none()


class BaseModel(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    tenant = models.ForeignKey(Tenant, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, related_name="+"
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, related_name="+"
    )
    version = models.PositiveIntegerField(default=1, editable=False)
    is_void = models.BooleanField(default=False, editable=False)

    objects = TenantManager()

    class Meta:
        abstract = True
        base_manager_name = "objects"

    @transaction.atomic
    def save(self, *args: Any, **kwargs: Any) -> None:
        active = scope.get()
        if active is None or (self.tenant_id is not None and self.tenant_id != active.tenant_id):
            raise PermissionDenied(_("An active tenant is required."))
        if kwargs.get("update_fields") is not None:
            raise ValueError("Save tenant records with a complete field set.")
        self.tenant_id = active.tenant_id
        self.updated_by_id = active.actor_id
        for field in self._meta.concrete_fields:
            if isinstance(field, models.ForeignKey):
                related = field.related_model
                foreign_key = field.value_from_object(self)
                if (
                    foreign_key is not None
                    and isinstance(related, type)
                    and issubclass(related, BaseModel)
                    and not related.objects.filter(pk=foreign_key).exists()
                ):
                    raise PermissionDenied(_("The related record does not belong to this tenant."))
        if self._state.adding:
            self.created_by_id = active.actor_id
            kwargs["force_insert"] = True
        else:
            previous = (
                type(self)
                .objects.select_for_update()
                .values_list("version", "is_void")
                .get(pk=self.pk)
            )
            version, is_void = previous
            if version != self.version or is_void:
                raise PermissionDenied(_("This record is closed or has changed."))
            self.version += 1
            kwargs["force_update"] = True
        super().save(*args, **kwargs)

    def delete(self, *args: Any, **kwargs: Any) -> tuple[int, dict[str, int]]:
        raise PermissionDenied(_("Tenant records must be voided."))


class Branch(BaseModel):
    name = models.CharField(max_length=150)
    code = models.SlugField()

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(fields=["tenant", "code"], name="tenant_branch_code_unique")
        ]


class TenantSetting(BaseModel):
    key = models.SlugField(max_length=100)
    value = models.JSONField()

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(fields=["tenant", "key"], name="tenant_setting_key_unique")
        ]


class FeatureFlag(BaseModel):
    code = models.SlugField(max_length=100)
    enabled = models.BooleanField(default=False)

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(fields=["tenant", "code"], name="tenant_flag_code_unique")
        ]
