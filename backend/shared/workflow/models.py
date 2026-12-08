from django.conf import settings
from django.db import models
from kernel.rbac.models import Role
from kernel.tenancy.models import BaseModel


class WorkflowDefinition(BaseModel):
    code = models.SlugField(max_length=70)
    label = models.CharField(max_length=150)
    steps = models.JSONField(default=list)

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(fields=["tenant", "code"], name="workflow_definition_code")
        ]


class WorkflowInstance(BaseModel):
    definition = models.ForeignKey(WorkflowDefinition, on_delete=models.PROTECT)
    object_type = models.CharField(max_length=100)
    object_id = models.UUIDField()
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    status = models.CharField(max_length=12, default="pending")
    active_position = models.PositiveSmallIntegerField(default=1)

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(
                fields=["tenant", "definition", "object_type", "object_id"],
                condition=models.Q(status__in=["pending", "approved"], is_void=False),
                name="workflow_active_request_unique",
            )
        ]


class ApprovalStep(BaseModel):
    instance = models.ForeignKey(WorkflowInstance, on_delete=models.PROTECT, related_name="steps")
    position = models.PositiveSmallIntegerField()
    role = models.ForeignKey(Role, on_delete=models.PROTECT, null=True)
    approver = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, related_name="+"
    )
    deadline = models.DateTimeField(null=True)
    sla_hours = models.PositiveSmallIntegerField()
    status = models.CharField(max_length=12, default="pending")
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, related_name="+"
    )
    note = models.CharField(max_length=300, blank=True)

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(fields=["instance", "position"], name="workflow_step_position"),
            models.CheckConstraint(
                condition=models.Q(role__isnull=True, approver__isnull=False)
                | models.Q(role__isnull=False, approver__isnull=True),
                name="workflow_step_single_approver_kind",
            ),
        ]


class TaskInbox(BaseModel):
    step = models.ForeignKey(ApprovalStep, on_delete=models.PROTECT)
    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    completed = models.BooleanField(default=False)

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(fields=["step", "recipient"], name="workflow_inbox_unique")
        ]
