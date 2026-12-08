from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from kernel.tenancy.models import BaseModel


class FileAsset(BaseModel):
    class ScanStatus(models.TextChoices):
        PENDING = "pending", _("Pending")
        CLEAN = "clean", _("Clean")
        REJECTED = "rejected", _("Rejected")

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    name = models.CharField(max_length=255)
    key = models.CharField(max_length=255, unique=True)
    mime = models.CharField(max_length=100)
    size = models.PositiveBigIntegerField()
    checksum = models.CharField(max_length=64)
    scan_status = models.CharField(max_length=12, choices=ScanStatus, default=ScanStatus.PENDING)
