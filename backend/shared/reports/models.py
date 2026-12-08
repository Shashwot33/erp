from django.conf import settings
from django.db import models
from kernel.tenancy.models import BaseModel


class SavedReport(BaseModel):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    dataset = models.SlugField(max_length=80)
    name = models.CharField(max_length=100)
    filters = models.JSONField(default=dict)

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(fields=["tenant", "owner", "name"], name="reports_owner_name")
        ]
