from uuid import UUID

from celery import shared_task
from kernel.accounts.models import Membership
from kernel.tenancy.context import tenant_scope

from packs.school.exams.exports import render_result_pdf
from packs.school.exams.models import MarksheetTemplate, Result
from packs.school.exams.services import compute_results


@shared_task  # type: ignore[untyped-decorator]
def calculate_exam(tenant: str, exam: str) -> int:
    with tenant_scope(UUID(tenant)):
        return len(compute_results(UUID(exam), dry_run=False))


@shared_task  # type: ignore[untyped-decorator]
def generate_marksheet(tenant: str, actor: str, result: str, template: str, kind: str) -> str:
    with tenant_scope(UUID(tenant)) as active:
        member = Membership.objects.select_related("user").get(user_id=actor, is_void=False)
        active.actor_id = member.user_id
        row = (
            Result.objects.select_for_update().select_related("exam").get(pk=result, is_void=False)
        )
        layout = MarksheetTemplate.objects.get(pk=template, is_void=False)
        asset = render_result_pdf(member.user, row, layout, kind)
        return str(asset.pk)
