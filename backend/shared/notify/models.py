from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _
from kernel.tenancy.models import BaseModel


class Channel(models.TextChoices):
    SMS = "sms", _("SMS")
    EMAIL = "email", _("Email")
    PUSH = "push", _("Push")
    IN_APP = "in_app", _("In-app")


class Template(BaseModel):
    code = models.SlugField(max_length=80)
    channel = models.CharField(max_length=10, choices=Channel)
    language = models.CharField(max_length=2, choices=[("en", "English"), ("ne", "Nepali")])
    subject = models.CharField(max_length=150, blank=True)
    body = models.TextField()

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(
                fields=["tenant", "code", "language", "channel"], name="notify_template_unique"
            )
        ]


class Message(BaseModel):
    template = models.ForeignKey(Template, on_delete=models.PROTECT)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True)
    destination = models.CharField(max_length=254)
    subject = models.CharField(max_length=200, blank=True)
    body = models.TextField()
    key = models.CharField(max_length=128)
    status = models.CharField(max_length=16, default="pending")
    sent_at = models.DateTimeField(null=True)
    read_at = models.DateTimeField(null=True, blank=True)
    read_all_batch = models.UUIDField(null=True, blank=True, editable=False)
    archived_at = models.DateTimeField(null=True, blank=True)
    attempts = models.PositiveSmallIntegerField(default=0)

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(fields=["tenant", "key"], name="notify_message_key_unique")
        ]


class DeliveryAttempt(BaseModel):
    message = models.ForeignKey(Message, on_delete=models.PROTECT, related_name="deliveries")
    attempt = models.PositiveSmallIntegerField()
    status = models.CharField(max_length=20)
    reference = models.CharField(max_length=200, blank=True)

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(fields=["message", "attempt"], name="notify_attempt_unique")
        ]


class UserPreference(BaseModel):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    channel = models.CharField(max_length=10, choices=Channel)
    enabled = models.BooleanField(default=True)

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(fields=["tenant", "user", "channel"], name="notify_pref_unique")
        ]


class InboxPreference(BaseModel):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    query = models.CharField(max_length=3500, blank=True)

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(fields=["tenant", "user"], name="notify_inbox_pref_unique")
        ]


class SmsCredit(BaseModel):
    balance = models.PositiveBigIntegerField(default=0)

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(fields=["tenant"], name="notify_credit_one_per_tenant")
        ]


class SmsUsage(BaseModel):
    credit = models.ForeignKey(SmsCredit, on_delete=models.PROTECT)
    message = models.OneToOneField(Message, on_delete=models.PROTECT, null=True)
    delta = models.BigIntegerField()
    reason = models.CharField(max_length=150)
