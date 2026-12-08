from django.db import models

from kernel.accounts.models import Membership
from kernel.tenancy.models import BaseModel


class Role(BaseModel):
    name = models.CharField(max_length=100)
    code = models.SlugField(max_length=60)
    grants = models.JSONField(default=dict)
    is_system = models.BooleanField(default=False, editable=False)

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(fields=["tenant", "code"], name="rbac_role_code_unique")
        ]


class UserRole(BaseModel):
    membership = models.ForeignKey(Membership, on_delete=models.PROTECT)
    role = models.ForeignKey(Role, on_delete=models.PROTECT)

    class Meta(BaseModel.Meta):
        constraints = [
            models.UniqueConstraint(
                fields=["tenant", "membership", "role"],
                condition=models.Q(is_void=False),
                name="rbac_active_user_role_unique",
            )
        ]
