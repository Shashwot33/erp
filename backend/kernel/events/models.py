from django.db import models

from kernel.tenancy.models import BaseModel


class OutboxEvent(BaseModel):
    kind = models.CharField(max_length=80)
    schema_version = models.PositiveSmallIntegerField(default=1)
    aggregate_id = models.UUIDField()
    delivered_at = models.DateTimeField(null=True)
    retry_after = models.DateTimeField(null=True)

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(
                fields=["tenant", "kind", "aggregate_id"], name="events_outbox_unique"
            ),
        ]
        indexes = [
            models.Index(
                fields=["tenant", "created_at"],
                condition=models.Q(delivered_at__isnull=True, is_void=False),
                name="events_outbox_pending",
            )
        ]
