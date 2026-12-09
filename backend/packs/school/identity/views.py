from typing import Any
from uuid import UUID

from django.db.models import QuerySet
from drf_spectacular.utils import extend_schema
from kernel.accounts.serializers import InputSerializer
from kernel.accounts.views import data_for
from kernel.audit.services import record
from kernel.rbac.permissions import RequiresPermission
from kernel.tenancy.models import TenantSetting
from rest_framework import generics, serializers
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from packs.school.identity import services
from packs.school.identity.models import Mailbox


class MailboxOutput(serializers.ModelSerializer[Mailbox]):
    class Meta:
        model = Mailbox
        fields = ("id", "address", "status", "failure_code", "credential_expires_at")


class QueueOutput(InputSerializer):
    queued = serializers.IntegerField()


class DomainInput(InputSerializer):
    domain = serializers.CharField(max_length=185, allow_blank=True)


class PasswordOutput(InputSerializer):
    password = serializers.CharField()


class IdentityView(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "school.identity.manage"


class Queue(generics.ListAPIView[Mailbox]):
    permission_classes = [RequiresPermission]
    permission_code = "school.identity.manage"
    serializer_class = MailboxOutput

    def get_queryset(self) -> QuerySet[Mailbox]:
        return Mailbox.objects.filter(is_void=False).order_by("-created_at", "pk")

    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        record("read_sensitive", "school_identity.mailbox")
        return super().get(request, *args, **kwargs)

    @extend_schema(request=None, responses=QueueOutput)
    def post(self, request: Request) -> Response:
        return Response({"queued": services.bulk_enqueue()})


class Domain(IdentityView):
    @extend_schema(responses=DomainInput)
    def get(self, request: Request) -> Response:
        value = (
            TenantSetting.objects.filter(key=services.DOMAIN_KEY, is_void=False)
            .values_list("value", flat=True)
            .first()
        )
        return Response({"domain": value or ""})

    @extend_schema(request=DomainInput, responses=DomainInput)
    def put(self, request: Request) -> Response:
        return Response(
            {"domain": services.configure_domain(data_for(DomainInput, request)["domain"])}
        )


class Retry(IdentityView):
    @extend_schema(request=None, responses={204: None})
    def post(self, request: Request, mailbox_id: UUID) -> Response:
        services.retry(mailbox_id)
        return Response(status=204)


class Claim(IdentityView):
    @extend_schema(request=None, responses=PasswordOutput)
    def post(self, request: Request, mailbox_id: UUID) -> Response:
        return Response({"password": services.claim_password(mailbox_id)})
