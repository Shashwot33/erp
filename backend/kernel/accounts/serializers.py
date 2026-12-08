from typing import Any

from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from kernel.accounts.models import DeviceSession, Membership

PHONE_PATTERN = r"^\+[1-9][0-9]{7,14}$"
OTP_PATTERN = r"^[0-9]{6}$"


class InputSerializer(serializers.Serializer[dict[str, Any]]):
    pass


class PasswordLoginInput(InputSerializer):
    identifier = serializers.CharField(max_length=254)
    password = serializers.CharField(max_length=128, trim_whitespace=False, write_only=True)
    device = serializers.CharField(max_length=150, default="", allow_blank=True)
    enroll_totp = serializers.BooleanField(default=False)


class PhoneInput(InputSerializer):
    phone = serializers.RegexField(PHONE_PATTERN, max_length=16)


class ResetRequestInput(InputSerializer):
    identifier = serializers.CharField(max_length=254)


class ChallengeInput(InputSerializer):
    challenge = serializers.UUIDField()
    code = serializers.RegexField(OTP_PATTERN, write_only=True)


class CodeLoginInput(ChallengeInput):
    device = serializers.CharField(max_length=150, default="", allow_blank=True)


class PasswordResetInput(ChallengeInput):
    password = serializers.CharField(max_length=128, trim_whitespace=False, write_only=True)


class PasswordInput(InputSerializer):
    password = serializers.CharField(max_length=128, trim_whitespace=False, write_only=True)


class TotpDisableInput(PasswordInput):
    code = serializers.RegexField(OTP_PATTERN, write_only=True)


class RefreshInput(InputSerializer):
    refresh = serializers.CharField(max_length=4096, write_only=True)


class ChallengeOutput(InputSerializer):
    challenge = serializers.UUIDField()


class FactorOutput(ChallengeOutput):
    factor = serializers.ChoiceField(choices=["totp", "totp_setup_required"])
    uri = serializers.CharField(required=False)


class TotpSetupOutput(ChallengeOutput):
    uri = serializers.CharField()


class TokenOutput(InputSerializer):
    access = serializers.CharField()
    refresh = serializers.CharField()


class SessionOutput(serializers.ModelSerializer[DeviceSession]):
    class Meta:
        model = DeviceSession
        fields = ("id", "label", "user_agent", "ip", "created_at", "expires_at")


class MemberOutput(serializers.ModelSerializer[Membership]):
    email = serializers.EmailField(source="user.email", read_only=True)
    phone = serializers.CharField(source="user.phone", read_only=True)

    class Meta:
        model = Membership
        fields: tuple[str, ...] = ("id", "user_id", "email", "phone", "display_name", "version")


class MeOutput(MemberOutput):
    totp_enabled = serializers.BooleanField()

    class Meta(MemberOutput.Meta):
        fields = (*MemberOutput.Meta.fields, "totp_enabled")


class MemberUpdate(InputSerializer):
    display_name = serializers.CharField(max_length=150)


class MemberCreate(MemberUpdate):
    email = serializers.EmailField(default=None, allow_null=True)
    phone = serializers.RegexField(PHONE_PATTERN, max_length=16, default=None, allow_null=True)
    password = serializers.CharField(max_length=128, trim_whitespace=False, write_only=True)

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        if not attrs["email"] and not attrs["phone"]:
            raise serializers.ValidationError(_("Provide an email or phone number."))
        return attrs
