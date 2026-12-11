from typing import cast
from uuid import UUID

from django.db.models import QuerySet
from drf_spectacular.utils import extend_schema
from kernel.accounts.models import User
from kernel.accounts.serializers import InputSerializer
from kernel.accounts.views import data_for
from kernel.rbac.permissions import RequiresPermission
from rest_framework import generics, serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from shared.notify.models import Message, Template
from shared.notify.selectors import active_in_app_for, sent_in_app_for, unread_in_app_for
from shared.notify.services import (
    add_sms_credit,
    enqueue,
    mark_all_in_app_read,
    set_in_app_archive_state,
    set_in_app_read_state,
)


class MessageInput(InputSerializer):
    template = serializers.UUIDField()
    key = serializers.CharField(max_length=128)
    destination = serializers.CharField(max_length=254)
    values = serializers.DictField(child=serializers.CharField(max_length=2000))
    user_id = serializers.UUIDField(required=False)


class MessageOutput(serializers.ModelSerializer[Message]):
    class Meta:
        model = Message
        fields: tuple[str, ...] = ("id", "subject", "body", "status", "sent_at")


class InboxMessageOutput(MessageOutput):
    template_code = serializers.CharField(source="template.code")

    class Meta(MessageOutput.Meta):
        fields = (*MessageOutput.Meta.fields, "template_code", "read_at", "archived_at")


class SendMessage(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "notify.send"

    @extend_schema(request=MessageInput, responses={202: MessageOutput})
    def post(self, request: Request) -> Response:
        data = data_for(MessageInput, request)
        template = Template.objects.get(pk=data.pop("template"), is_void=False)
        message = enqueue(template, **data)
        return Response(MessageOutput(message).data, status=202)


class CreditInput(InputSerializer):
    amount = serializers.IntegerField(min_value=1, max_value=2**63 - 1)
    reason = serializers.CharField(max_length=150)


class CreditOutput(InputSerializer):
    balance = serializers.IntegerField()


class Credit(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "notify.credit"

    @extend_schema(request=CreditInput, responses=CreditOutput)
    def post(self, request: Request) -> Response:
        credit = add_sms_credit(**data_for(CreditInput, request))
        return Response({"balance": credit.balance})


class InboxFilter(InputSerializer):
    filter = serializers.ChoiceField(choices=("all", "unread", "archived"), default="all")


@extend_schema(parameters=[InboxFilter])
class InAppInbox(generics.ListAPIView[Message]):
    permission_classes = [IsAuthenticated]
    permission_code = "auth.self"
    serializer_class = InboxMessageOutput

    def get_queryset(self) -> QuerySet[Message]:
        if getattr(self, "swagger_fake_view", False):
            return Message.objects.none()
        filters = InboxFilter(data=self.request.query_params)
        filters.is_valid(raise_exception=True)
        user = cast(User, self.request.user)
        match filters.validated_data["filter"]:
            case "unread":
                messages = unread_in_app_for(user)
            case "archived":
                messages = sent_in_app_for(user).filter(archived_at__isnull=False)
            case _:
                messages = active_in_app_for(user)
        return messages.select_related("template").order_by("-sent_at", "id")


class InboxUnreadCountOutput(InputSerializer):
    unread_count = serializers.IntegerField()


class InboxUnreadCount(APIView):
    permission_classes = [IsAuthenticated]
    permission_code = "auth.self"

    @extend_schema(responses=InboxUnreadCountOutput)
    def get(self, request: Request) -> Response:
        unread = unread_in_app_for(cast(User, request.user)).count()
        return Response({"unread_count": unread}, headers={"Cache-Control": "no-store"})


class InboxReadOutput(InputSerializer):
    read_at = serializers.DateTimeField()


class InboxRead(APIView):
    permission_classes = [IsAuthenticated]
    permission_code = "auth.self"

    @extend_schema(request=None, responses=InboxReadOutput)
    def post(self, request: Request, message_id: UUID) -> Response:
        (message,) = set_in_app_read_state(cast(User, request.user), [message_id], read=True)
        return Response(
            InboxReadOutput({"read_at": message.read_at}).data,
            headers={"Cache-Control": "no-store"},
        )


class InboxMarkUnread(APIView):
    permission_classes = [IsAuthenticated]
    permission_code = "auth.self"

    @extend_schema(request=None, responses={204: None})
    def post(self, request: Request, message_id: UUID) -> Response:
        set_in_app_read_state(cast(User, request.user), [message_id], read=False)
        return Response(status=204)


class InboxReadAll(APIView):
    permission_classes = [IsAuthenticated]
    permission_code = "auth.self"

    @extend_schema(request=None, responses={204: None})
    def post(self, request: Request) -> Response:
        mark_all_in_app_read(cast(User, request.user))
        return Response(status=204)


class InboxArchiveState(APIView):
    permission_classes = [IsAuthenticated]
    permission_code = "auth.self"
    archived = True

    @extend_schema(request=None, responses={204: None})
    def post(self, request: Request, message_id: UUID) -> Response:
        set_in_app_archive_state(cast(User, request.user), [message_id], archived=self.archived)
        return Response(status=204)


class InboxBulkSelection(InputSerializer):
    message_ids = serializers.ListField(child=serializers.UUIDField(), min_length=1, max_length=50)


class InboxBulkArchiveState(APIView):
    permission_classes = [IsAuthenticated]
    permission_code = "auth.self"
    archived = True

    @extend_schema(request=InboxBulkSelection, responses={204: None})
    def post(self, request: Request) -> Response:
        data = data_for(InboxBulkSelection, request)
        set_in_app_archive_state(
            cast(User, request.user), data["message_ids"], archived=self.archived
        )
        return Response(status=204)


class InboxBulkReadState(APIView):
    permission_classes = [IsAuthenticated]
    permission_code = "auth.self"
    read = True

    @extend_schema(request=InboxBulkSelection, responses={204: None})
    def post(self, request: Request) -> Response:
        data = data_for(InboxBulkSelection, request)
        set_in_app_read_state(cast(User, request.user), data["message_ids"], read=self.read)
        return Response(status=204)
