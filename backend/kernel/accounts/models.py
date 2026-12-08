from __future__ import annotations

from typing import Any
from uuid import uuid4

from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.db import models

from kernel.tenancy.models import BaseModel


class UserManager(BaseUserManager["User"]):
    def create_user(
        self, email: str | None = None, password: str | None = None, **fields: Any
    ) -> User:
        phone = fields.pop("phone", None)
        if not email and not phone:
            raise ValueError("An email or phone is required.")
        user = self.model(email=email.strip().lower() if email else None, phone=phone, **fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def get_by_natural_key(self, username: str | None) -> User:
        if not username:
            raise self.model.DoesNotExist
        if "@" in username:
            return self.get(email=username.strip().lower())
        return self.get(phone=username.strip())


class User(AbstractBaseUser):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    email = models.EmailField(unique=True, null=True, blank=True)
    phone = models.CharField(max_length=16, unique=True, null=True, blank=True)
    is_active = models.BooleanField(default=True)
    totp_secret = models.TextField(blank=True)
    totp_counter = models.BigIntegerField(default=-1)

    USERNAME_FIELD = "email"
    objects = UserManager()

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(email__isnull=False) | models.Q(phone__isnull=False),
                name="accounts_user_has_identifier",
            )
        ]


class Membership(BaseModel):
    user = models.ForeignKey(User, on_delete=models.PROTECT)
    display_name = models.CharField(max_length=150)

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(fields=["tenant", "user"], name="account_membership_unique")
        ]


class DeviceSession(BaseModel):
    user = models.ForeignKey(User, on_delete=models.PROTECT)
    refresh_jti = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()
    label = models.CharField(max_length=150, blank=True)
    user_agent = models.CharField(max_length=512, blank=True)
    ip = models.GenericIPAddressField(null=True)


class Challenge(BaseModel):
    user = models.ForeignKey(User, on_delete=models.PROTECT, null=True)
    purpose = models.CharField(max_length=20)
    digest = models.CharField(max_length=128, blank=True)
    expires_at = models.DateTimeField()
    attempts = models.PositiveSmallIntegerField(default=0)
    metadata = models.JSONField(default=dict)


class RateLimit(BaseModel):
    bucket = models.CharField(max_length=64)
    count = models.PositiveIntegerField(default=0)
    window = models.DateTimeField()

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(fields=["tenant", "bucket"], name="auth_rate_bucket_unique")
        ]
