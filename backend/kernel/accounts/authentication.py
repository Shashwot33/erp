from django.utils.translation import gettext as _
from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.tokens import Token

from kernel.accounts.demo import eligible
from kernel.accounts.models import User
from kernel.accounts.selectors import active_sessions, member_for_user
from kernel.accounts.services import AUTH_FAILURE, credential_stamp, parse_uuid, set_actor
from kernel.rbac.services import requires_totp
from kernel.tenancy.context import tenant_id


class TenantJWTAuthentication(JWTAuthentication):
    def get_user(self, validated_token: Token) -> User:  # type: ignore[override]
        key = tenant_id()
        if key is None or validated_token.get("tenant") != str(key):
            raise AuthenticationFailed(_(AUTH_FAILURE))
        user = super().get_user(validated_token)
        session_id = parse_uuid(validated_token.get("sid"))
        totp_at = validated_token.get("totp_at", 0)
        demo = validated_token.get("demo") is True
        if (
            not isinstance(user, User)
            or validated_token.get("credential") != credential_stamp(user)
            or member_for_user(user) is None
            or not active_sessions(user.pk).filter(pk=session_id).exists()
            or (demo and not eligible(user))
            or (
                not demo
                and requires_totp(user)
                and (not user.totp_secret or type(totp_at) is not int or totp_at <= 0)
            )
        ):
            raise AuthenticationFailed(_(AUTH_FAILURE))
        set_actor(user)
        return user
