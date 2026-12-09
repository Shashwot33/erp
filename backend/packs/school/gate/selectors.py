from uuid import UUID

from django.db.models import QuerySet
from kernel.accounts.models import User
from kernel.tenancy.models import FeatureFlag

from packs.school.students.models import GuardianLink


def enabled(code: str) -> bool:
    return FeatureFlag.objects.filter(code=code, enabled=True, is_void=False).exists()


def primary_guardians(actor: User, student_id: UUID) -> QuerySet[GuardianLink]:
    return GuardianLink.objects.filter(
        student_id=student_id,
        account=actor,
        is_primary=True,
        is_void=False,
        relation__is_void=False,
        relation__person__is_void=False,
    )
