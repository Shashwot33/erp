from rest_framework import serializers

from kernel.accounts.serializers import InputSerializer
from kernel.rbac.models import Role, UserRole


class RoleOutput(serializers.ModelSerializer[Role]):
    class Meta:
        model = Role
        fields = ("id", "name", "code", "grants", "is_system", "version")


class RoleInput(InputSerializer):
    name = serializers.CharField(max_length=100)
    code = serializers.SlugField(max_length=60)
    grants = serializers.DictField(child=serializers.CharField(allow_null=True))


class RoleUpdate(InputSerializer):
    name = serializers.CharField(max_length=100, required=False)
    grants = serializers.DictField(child=serializers.CharField(allow_null=True), required=False)


class AssignmentOutput(serializers.ModelSerializer[UserRole]):
    class Meta:
        model = UserRole
        fields = ("id", "membership_id", "role_id")
