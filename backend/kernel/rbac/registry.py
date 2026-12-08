from collections.abc import Callable

from kernel.accounts.models import User

PermissionPolicy = Callable[[User, object], bool]
permissions: set[str] = set()
policies: dict[str, PermissionPolicy] = {}


def register_permissions(*codes: str) -> None:
    permissions.update(codes)


def register_policy(code: str, policy: PermissionPolicy) -> None:
    if code in policies and policies[code] is not policy:
        raise ValueError(f"Policy '{code}' is already registered.")
    policies[code] = policy


def owns_class(user: User, obj: object) -> bool:
    return getattr(obj, "teacher_id", None) == user.pk
