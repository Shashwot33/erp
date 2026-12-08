from collections.abc import Iterable
from datetime import timedelta
from typing import Any
from uuid import UUID

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Model
from django.utils import timezone
from django.utils.translation import gettext as _
from kernel.accounts.models import Membership, User
from kernel.rbac.models import Role, UserRole
from kernel.tenancy.models import BaseModel

from shared.workflow.models import ApprovalStep, TaskInbox, WorkflowDefinition, WorkflowInstance


def activate(step: ApprovalStep) -> None:
    recipients: Iterable[UUID]
    if step.approver_id:
        recipients = Membership.objects.filter(
            user_id=step.approver_id, is_void=False, user__is_active=True
        ).values_list("user_id", flat=True)
    elif step.role_id:
        recipients = UserRole.objects.filter(
            role_id=step.role_id,
            is_void=False,
            role__is_void=False,
            membership__is_void=False,
            membership__user__is_active=True,
        ).values_list("membership__user_id", flat=True)
    else:
        raise ValidationError(_("This workflow step has no eligible approver."))
    ids = set(recipients)
    ids.discard(step.instance.requested_by_id)
    if not ids:
        raise ValidationError(_("This workflow step has no eligible approver."))
    step.deadline = timezone.now() + timedelta(hours=step.sla_hours)
    step.save()
    for user_id in sorted(ids):
        TaskInbox.objects.get_or_create(step=step, recipient_id=user_id)


@transaction.atomic
def start_workflow(definition_code: str, obj: BaseModel, requested_by: User) -> WorkflowInstance:
    type(obj).objects.get(pk=obj.pk, is_void=False)
    definition = WorkflowDefinition.objects.select_for_update().get(
        code=definition_code, is_void=False
    )
    existing = WorkflowInstance.objects.filter(
        definition=definition,
        object_type=obj._meta.label_lower,
        object_id=obj.pk,
        status__in=["pending", "approved"],
        is_void=False,
    ).first()
    if existing:
        return existing
    if not isinstance(definition.steps, list) or not 1 <= len(definition.steps) <= 20:
        raise ValidationError(_("Configure between one and twenty approval steps."))
    instance = WorkflowInstance.objects.create(
        definition=definition,
        object_type=obj._meta.label_lower,
        object_id=obj.pk,
        requested_by=requested_by,
    )
    steps = []
    for position, spec in enumerate(definition.steps, start=1):
        if not isinstance(spec, dict):
            raise ValidationError(_("The workflow step is invalid."))
        role = spec.get("role")
        user_id = spec.get("user")
        hours = spec.get("sla_hours")
        if bool(role) == bool(user_id) or type(hours) is not int or not 1 <= hours <= 8760:
            raise ValidationError(_("Choose one approver and a positive SLA for each step."))
        role_id = Role.objects.get(code=role, is_void=False).pk if role else None
        if user_id:
            user_id = Membership.objects.get(user_id=user_id, is_void=False).user_id
        steps.append(
            ApprovalStep.objects.create(
                instance=instance,
                position=position,
                role_id=role_id,
                approver_id=user_id,
                sla_hours=hours,
            )
        )
    activate(steps[0])
    return instance


@transaction.atomic
def decide(user: User, task_id: UUID, *, approve: bool, note: str = "") -> WorkflowInstance:
    task = TaskInbox.objects.select_related("step").get(pk=task_id, recipient=user, is_void=False)
    instance = WorkflowInstance.objects.select_for_update().get(pk=task.step.instance_id)
    step = ApprovalStep.objects.select_for_update().get(pk=task.step_id)
    if task.completed or instance.status != "pending" or instance.active_position != step.position:
        raise ValidationError(_("This approval task is no longer pending."))
    if (
        step.role_id
        and not UserRole.objects.filter(
            role_id=step.role_id,
            membership__user=user,
            is_void=False,
            role__is_void=False,
            membership__is_void=False,
        ).exists()
    ):
        raise PermissionDenied(_("You no longer hold the approval role."))
    step.status = "approved" if approve else "rejected"
    step.decided_by = user
    step.note = note
    step.save()
    for peer in TaskInbox.objects.select_for_update().filter(step=step, completed=False):
        peer.completed = True
        peer.save()
    following = instance.steps.filter(position=step.position + 1).first() if approve else None
    if following:
        instance.active_position = following.position
        activate(following)
    else:
        instance.status = step.status
    instance.save()
    return instance


class WorkflowApproval:
    def approved(self, rule: Model, approval_id: UUID | None) -> bool:
        return (
            approval_id is not None
            and WorkflowInstance.objects.filter(
                pk=approval_id,
                object_type=rule._meta.label_lower,
                object_id=rule.pk,
                status="approved",
                is_void=False,
            ).exists()
        )


@transaction.atomic
def configure_workflow(code: str, label: str, steps: list[dict[str, Any]]) -> WorkflowDefinition:
    definition, created = WorkflowDefinition.objects.select_for_update().get_or_create(
        code=code,
        defaults={"label": label, "steps": steps},
    )
    if not created:
        definition.label = label
        definition.steps = steps
        definition.save()
    return definition
