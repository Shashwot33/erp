from django.db.models import QuerySet

from kernel.rbac.models import Role


def roles() -> QuerySet[Role]:
    return Role.objects.filter(is_void=False).order_by("code")
