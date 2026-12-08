from typing import Any, cast
from uuid import UUID

from django.db.models import QuerySet
from drf_spectacular.utils import PolymorphicProxySerializer, extend_schema
from rest_framework import generics, status
from rest_framework.exceptions import NotFound
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView, exception_handler

from kernel.accounts import selectors, services
from kernel.accounts.models import DeviceSession, Membership, User
from kernel.accounts.serializers import (
    ChallengeInput,
    ChallengeOutput,
    CodeLoginInput,
    FactorOutput,
    InputSerializer,
    MemberCreate,
    MemberOutput,
    MemberUpdate,
    MeOutput,
    PasswordInput,
    PasswordLoginInput,
    PasswordResetInput,
    PhoneInput,
    RefreshInput,
    ResetRequestInput,
    SessionOutput,
    TokenOutput,
    TotpDisableInput,
    TotpSetupOutput,
)
from kernel.audit.services import record
from kernel.rbac.permissions import RequiresPermission

LOGIN_RESPONSE = PolymorphicProxySerializer(
    component_name="SignInResult",
    serializers=[TokenOutput, FactorOutput],
    resource_type_field_name=None,
)


def data_for(serializer_class: type[InputSerializer], request: Request) -> dict[str, Any]:
    serializer = serializer_class(data=request.data)
    serializer.is_valid(raise_exception=True)
    return cast(dict[str, Any], serializer.validated_data)


def handle_exception(exc: Exception, context: dict[str, Any]) -> Response | None:
    from django.core.exceptions import ObjectDoesNotExist, ValidationError
    from rest_framework.exceptions import ValidationError as ApiValidationError

    if isinstance(exc, ObjectDoesNotExist):
        exc = NotFound()
    if isinstance(exc, ValidationError):
        exc = ApiValidationError(exc.messages)
    return exception_handler(exc, context)


class PublicAuth(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    permission_code = "auth.public"

    def get_authenticate_header(self, request: Request) -> str:
        return 'Bearer realm="api"'


class PasswordLogin(PublicAuth):
    @extend_schema(request=PasswordLoginInput, responses=LOGIN_RESPONSE)
    def post(self, request: Request) -> Response:
        data = data_for(PasswordLoginInput, request)
        return Response(
            services.password_login(
                data["identifier"],
                data["password"],
                data["device"],
                enroll_totp=data["enroll_totp"],
            )
        )


class SmsRequest(PublicAuth):
    @extend_schema(request=PhoneInput, responses={202: ChallengeOutput})
    def post(self, request: Request) -> Response:
        data = data_for(PhoneInput, request)
        challenge = services.request_code(data["phone"], "sms_login")
        return Response({"challenge": challenge}, status=status.HTTP_202_ACCEPTED)


class SmsVerify(PublicAuth):
    @extend_schema(request=CodeLoginInput, responses=LOGIN_RESPONSE)
    def post(self, request: Request) -> Response:
        data = data_for(CodeLoginInput, request)
        return Response(
            services.code_login(data["challenge"], "sms_login", data["code"], data["device"])
        )


class TotpLogin(PublicAuth):
    @extend_schema(request=CodeLoginInput, responses=TokenOutput)
    def post(self, request: Request) -> Response:
        data = data_for(CodeLoginInput, request)
        return Response(
            services.code_login(data["challenge"], "totp_login", data["code"], data["device"])
        )


class Refresh(PublicAuth):
    @extend_schema(request=RefreshInput, responses=TokenOutput)
    def post(self, request: Request) -> Response:
        return Response(services.rotate(data_for(RefreshInput, request)["refresh"]))


class TotpEnroll(PublicAuth):
    @extend_schema(request=CodeLoginInput, responses=TokenOutput)
    def post(self, request: Request) -> Response:
        data = data_for(CodeLoginInput, request)
        return Response(
            services.code_login(data["challenge"], "totp_enroll", data["code"], data["device"])
        )


class ResetRequest(PublicAuth):
    @extend_schema(request=ResetRequestInput, responses={202: ChallengeOutput})
    def post(self, request: Request) -> Response:
        data = data_for(ResetRequestInput, request)
        challenge = services.request_code(data["identifier"], "reset")
        return Response({"challenge": challenge}, status=status.HTTP_202_ACCEPTED)


class ResetConfirm(PublicAuth):
    @extend_schema(request=PasswordResetInput, responses={204: None})
    def post(self, request: Request) -> Response:
        data = data_for(PasswordResetInput, request)
        services.reset_password(data["challenge"], data["code"], data["password"])
        return Response(status=status.HTTP_204_NO_CONTENT)


class TotpSetup(APIView):
    permission_classes = [IsAuthenticated]
    permission_code = "auth.self"

    @extend_schema(request=PasswordInput, responses=TotpSetupOutput)
    def post(self, request: Request) -> Response:
        user = cast(User, request.user)
        challenge, uri = services.begin_totp(user, data_for(PasswordInput, request)["password"])
        response = Response({"challenge": challenge, "uri": uri})
        response["Cache-Control"] = "no-store"
        return response


class TotpConfirm(APIView):
    permission_classes = [IsAuthenticated]
    permission_code = "auth.self"

    @extend_schema(request=ChallengeInput, responses={204: None})
    def post(self, request: Request) -> Response:
        data = data_for(ChallengeInput, request)
        services.confirm_totp(cast(User, request.user), data["challenge"], data["code"])
        return Response(status=status.HTTP_204_NO_CONTENT)


class TotpDisable(APIView):
    permission_classes = [IsAuthenticated]
    permission_code = "auth.self"

    @extend_schema(request=TotpDisableInput, responses={204: None})
    def post(self, request: Request) -> Response:
        data = data_for(TotpDisableInput, request)
        services.disable_totp(cast(User, request.user), data["password"], data["code"])
        return Response(status=status.HTTP_204_NO_CONTENT)


class Me(APIView):
    permission_classes = [IsAuthenticated]
    permission_code = "auth.self"

    @extend_schema(responses=MeOutput)
    def get(self, request: Request) -> Response:
        user = cast(User, request.user)
        member = selectors.member_for_user(user)
        if member is None:
            raise NotFound()
        data = dict(MemberOutput(member).data)
        data["totp_enabled"] = bool(user.totp_secret)
        return Response(data)


class SessionList(generics.ListAPIView[DeviceSession]):
    permission_classes = [IsAuthenticated]
    permission_code = "auth.self"
    serializer_class = SessionOutput

    def get_queryset(self) -> QuerySet[DeviceSession]:
        if getattr(self, "swagger_fake_view", False):
            return DeviceSession.objects.none()
        user = cast(User, self.request.user)
        return selectors.active_sessions(user.pk)

    def list(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        response = super().list(request, *args, **kwargs)
        record("read_sensitive", "accounts.devicesession")
        return response


class SessionDetail(APIView):
    permission_classes = [IsAuthenticated]
    permission_code = "auth.self"

    @extend_schema(responses={204: None})
    def delete(self, request: Request, session_id: UUID) -> Response:
        services.revoke_session(cast(User, request.user), session_id)
        return Response(status=status.HTTP_204_NO_CONTENT)


class MemberList(generics.ListCreateAPIView[Membership]):
    permission_classes = [RequiresPermission]
    serializer_class = MemberOutput

    @property
    def permission_code(self) -> str:
        return "users.write" if self.request.method == "POST" else "users.read"

    def get_queryset(self) -> QuerySet[Membership]:
        return selectors.members()

    def list(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        record("read_sensitive", "accounts.membership")
        return super().list(request, *args, **kwargs)

    @extend_schema(request=MemberCreate, responses={201: MemberOutput})
    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        data = data_for(MemberCreate, request)
        member = services.create_member(**data)
        return Response(MemberOutput(member).data, status=status.HTTP_201_CREATED)


class MemberDetail(APIView):
    permission_classes = [RequiresPermission]

    @property
    def permission_code(self) -> str:
        return "users.read" if self.request.method in {"GET", "HEAD", "OPTIONS"} else "users.write"

    @extend_schema(responses=MemberOutput)
    def get(self, request: Request, member_id: UUID) -> Response:
        member = selectors.members().get(pk=member_id)
        record("read_sensitive", "accounts.membership", member_id)
        return Response(MemberOutput(member).data)

    @extend_schema(request=MemberUpdate, responses=MemberOutput)
    def patch(self, request: Request, member_id: UUID) -> Response:
        member = services.update_member(member_id, data_for(MemberUpdate, request)["display_name"])
        return Response(MemberOutput(member).data)

    @extend_schema(responses={204: None})
    def delete(self, request: Request, member_id: UUID) -> Response:
        services.void_member(member_id)
        return Response(status=status.HTTP_204_NO_CONTENT)
