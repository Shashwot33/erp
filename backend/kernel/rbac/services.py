from uuid import UUID

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils.translation import gettext as _

from kernel.accounts.models import Membership, User
from kernel.rbac.models import Role, UserRole
from kernel.rbac.registry import permissions, policies, role_defaults

DEFAULT_ROLES: dict[str, tuple[str, tuple[str, ...]]] = {
    "owner": ("Owner", ("users.read", "users.write", "roles.read", "roles.write", "audit.read")),
    "admin": ("Admin", ("users.read", "users.write", "roles.read", "audit.read")),
    "accountant": ("Accountant", ()),
    "teacher": ("Teacher", ()),
    "parent": ("Parent", ()),
    "student": ("Student", ()),
    "receptionist": ("Receptionist", ()),
    "super_admin": (
        "Super Admin",
        ("users.read", "users.write", "roles.read", "roles.write", "audit.read"),
    ),
    "principal": ("Principal", ("users.read", "roles.read", "audit.read")),
    "coordinator": ("Coordinator", ()),
    "canteen_vendor": ("Canteen Vendor", ()),
    "gate_operator": ("Gate Operator", ()),
    "nurse": ("Nurse", ()),
}
TOTP_ROLES = ("super_admin", "principal", "accountant")


def requires_totp(user: User) -> bool:
    return UserRole.objects.filter(
        membership__user=user,
        membership__is_void=False,
        is_void=False,
        role__is_system=True,
        role__is_void=False,
        role__code__in=TOTP_ROLES,
    ).exists()


def default_grants(code: str) -> set[str]:
    grants = set(DEFAULT_ROLES[code][1]) | role_defaults.get(code, set())
    if code == "super_admin":
        grants |= role_defaults.get("owner", set())
    return grants


@transaction.atomic
def seed_default_roles() -> None:
    for code, (name, _grants) in DEFAULT_ROLES.items():
        defaults = dict.fromkeys(default_grants(code), None)
        role, created = Role.objects.select_for_update().get_or_create(
            code=code,
            defaults={"name": name, "grants": defaults, "is_system": True},
        )
        if not created and role.is_system and not role.is_void:
            merged = defaults | role.grants
            if merged != role.grants:
                role.grants = merged
                role.save()


def has_permission(
    user: User, code: str, obj: object | None = None, *, object_check: bool = False
) -> bool:
    if not user.is_active or code not in permissions:
        return False
    assignments = UserRole.objects.filter(
        membership__user=user, membership__is_void=False, role__is_void=False, is_void=False
    ).select_related("role")
    for assignment in assignments:
        grants = assignment.role.grants
        if code not in grants:
            continue
        rule = grants[code]
        if rule is None:
            return True
        if object_check and obj is None:
            return True
        if obj is not None and rule in policies and policies[rule](user, obj):
            return True
    return False


def validate_grants(grants: dict[str, str | None]) -> None:
    if "roles.write" in grants:
        raise ValidationError(_("Role administration is reserved for tenant owners."))
    if any(code not in permissions for code in grants):
        raise ValidationError(_("Unknown permission code."))
    if any(rule is not None and rule not in policies for rule in grants.values()):
        raise ValidationError(_("Unknown object policy."))


@transaction.atomic
def assign_role(member_id: UUID, role_id: UUID) -> UserRole:
    member = Membership.objects.select_for_update().get(pk=member_id, is_void=False)
    role = Role.objects.get(pk=role_id, is_void=False)
    assignment, _created = UserRole.objects.get_or_create(
        membership=member, role=role, is_void=False
    )
    return assignment


@transaction.atomic
def revoke_role(member_id: UUID, role_id: UUID) -> None:
    assignment = UserRole.objects.select_for_update().get(
        membership_id=member_id, role_id=role_id, is_void=False
    )
    if assignment.role.code == "owner":
        raise ValidationError(_("Owner assignments require the tenant recovery procedure."))
    assignment.is_void = True
    assignment.save()


@transaction.atomic
def create_role(name: str, code: str, grants: dict[str, str | None]) -> Role:
    validate_grants(grants)
    try:
        with transaction.atomic():
            return Role.objects.create(name=name, code=code, grants=grants)
    except IntegrityError as exc:
        raise ValidationError(_("This role code is already in use.")) from exc


@transaction.atomic
def update_role(
    role_id: UUID, *, name: str | None = None, grants: dict[str, str | None] | None = None
) -> Role:
    role = Role.objects.select_for_update().get(pk=role_id, is_void=False)
    if role.is_system:
        raise ValidationError(_("System roles cannot be edited."))
    if name is not None:
        role.name = name
    if grants is not None:
        validate_grants(grants)
        role.grants = grants
    role.save()
    return role


@transaction.atomic
def void_role(role_id: UUID) -> None:
    role = Role.objects.select_for_update().get(pk=role_id, is_void=False)
    if role.is_system:
        raise ValidationError(_("System roles cannot be voided."))
    role.is_void = True
    role.save()
