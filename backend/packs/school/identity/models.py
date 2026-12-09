from django.db import models
from django.utils.translation import gettext_lazy as _
from kernel.people.models import Person
from kernel.tenancy.models import BaseModel


class Mailbox(BaseModel):
    class Status(models.TextChoices):
        PENDING = "pending", _("Pending")
        CREATED = "created", _("Created")
        FAILED = "failed", _("Failed")
        SUSPENDED = "suspended", _("Suspended")

    person = models.OneToOneField(Person, on_delete=models.PROTECT)
    address = models.EmailField()
    status = models.CharField(choices=Status.choices, max_length=12, default=Status.PENDING)
    suspend_requested = models.BooleanField(default=False)
    pending_action = models.CharField(max_length=12, blank=True)
    process_after = models.DateTimeField(null=True)
    credential_envelope = models.TextField(blank=True)
    credential_expires_at = models.DateTimeField(null=True)
    idempotency_key = models.CharField(max_length=100)
    failure_code = models.CharField(max_length=40, blank=True)

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(fields=("tenant", "address"), name="school_mailbox_address"),
            models.UniqueConstraint(
                fields=("tenant", "idempotency_key"), name="school_mailbox_request"
            ),
        ]


class FakeMailbox(BaseModel):
    mailbox = models.OneToOneField(Mailbox, on_delete=models.PROTECT)
    initial_password_hash = models.CharField(max_length=180)
    must_change_password = models.BooleanField(default=True)
    suspended = models.BooleanField(default=False)
