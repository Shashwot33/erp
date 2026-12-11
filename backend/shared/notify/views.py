from datetime import timedelta
from typing import Any, cast
from uuid import UUID

from django.conf import settings
from django.db.models import F, Q, QuerySet
from django.http import QueryDict
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from drf_spectacular.utils import extend_schema
from kernel.accounts.models import User
from kernel.accounts.serializers import InputSerializer
from kernel.accounts.views import data_for
from kernel.rbac.permissions import RequiresPermission
from rest_framework import generics, serializers
from rest_framework.exceptions import APIException
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from shared.notify.models import Message, Template
from shared.notify.selectors import (
    active_in_app_for,
    inbox_preference,
    sent_in_app_for,
    unread_in_app_for,
)
from shared.notify.services import (
    InboxStateField,
    InboxUndoConflict,
    add_sms_credit,
    change_in_app_state,
    enqueue,
    mark_all_in_app_read,
    save_inbox_preference,
    sign_in_app_undo,
    undo_in_app_change,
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


INBOX_PERIOD_DAYS = {"today": 1, "last_7_days": 7, "last_30_days": 30}


class InboxFilter(InputSerializer):
    filter = serializers.ChoiceField(choices=("all", "unread", "archived"), default="all")
    search = serializers.CharField(max_length=200, allow_blank=True, default="")
    from_date = serializers.DateField(required=False)
    to_date = serializers.DateField(required=False)
    period = serializers.ChoiceField(choices=tuple(INBOX_PERIOD_DAYS), required=False)
    sort = serializers.ChoiceField(choices=("newest", "oldest"), default="newest")
    type = serializers.ChoiceField(
        choices=("all", "general", *settings.NOTIFY_INBOX_TYPES), default="all"
    )

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        start, end = attrs.get("from_date"), attrs.get("to_date")
        if attrs.get("period") and (start or end):
            raise serializers.ValidationError(
                {"period": _("Choose a quick filter or a date range.")}
            )
        if start and end and start > end:
            raise serializers.ValidationError(
                {"to_date": _("End date must be on or after start date.")}
            )
        return attrs


class InboxPreferenceInput(InputSerializer):
    query = serializers.CharField(max_length=3500, allow_blank=True)

    def validate_query(self, value: str) -> str:
        query = QueryDict(value)
        filters = InboxFilter(data=query)
        if set(query) - set(filters.fields):
            raise serializers.ValidationError(_("Unknown inbox filter."))
        if any(len(values) != 1 for _, values in query.lists()):
            raise serializers.ValidationError(_("Each inbox filter must have one value."))
        filters.is_valid(raise_exception=True)
        return query.urlencode()


class InboxPreferenceOutput(InputSerializer):
    query = serializers.CharField(allow_blank=True, allow_null=True)


class InboxPreferences(APIView):
    permission_classes = [IsAuthenticated]
    permission_code = "auth.self"

    @extend_schema(responses=InboxPreferenceOutput)
    def get(self, request: Request) -> Response:
        query = inbox_preference(cast(User, request.user))
        return Response({"query": query}, headers={"Cache-Control": "no-store"})

    @extend_schema(request=InboxPreferenceInput, responses=InboxPreferenceOutput)
    def post(self, request: Request) -> Response:
        filters = data_for(InboxPreferenceInput, request)
        query = save_inbox_preference(cast(User, request.user), filters["query"])
        return Response({"query": query}, headers={"Cache-Control": "no-store"})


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
        notification_type = filters.validated_data["type"]
        if notification_type == "general":
            messages = messages.exclude(
                template__code__in=[
                    code for codes in settings.NOTIFY_INBOX_TYPES.values() for code in codes
                ]
            )
        elif notification_type != "all":
            messages = messages.filter(
                template__code__in=settings.NOTIFY_INBOX_TYPES[notification_type]
            )
        term = filters.validated_data["search"]
        if term:
            messages = messages.filter(Q(subject__icontains=term) | Q(body__icontains=term))
        start = filters.validated_data.get("from_date")
        end = filters.validated_data.get("to_date")
        if period := filters.validated_data.get("period"):
            end = timezone.localdate()
            start = end - timedelta(days=INBOX_PERIOD_DAYS[period] - 1)
        if start:
            messages = messages.filter(sent_at__date__gte=start)
        if end:
            messages = messages.filter(sent_at__date__lte=end)
        delivery = F("sent_at")
        ordering = (
            delivery.asc(nulls_last=True)
            if filters.validated_data["sort"] == "oldest"
            else delivery.desc(nulls_last=True)
        )
        return messages.select_related("template").order_by(ordering, "id")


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
        (message,), _changes = change_in_app_state(
            cast(User, request.user), [message_id], field="read_at", enabled=True
        )
        return Response(
            InboxReadOutput({"read_at": message.read_at}).data,
            headers={"Cache-Control": "no-store"},
        )


class InboxMarkUnread(APIView):
    permission_classes = [IsAuthenticated]
    permission_code = "auth.self"

    @extend_schema(request=None, responses={204: None})
    def post(self, request: Request, message_id: UUID) -> Response:
        change_in_app_state(cast(User, request.user), [message_id], field="read_at", enabled=False)
        return Response(status=204)


class InboxUndoOption(InputSerializer):
    with_undo = serializers.BooleanField(default=False)


class InboxBulkStateOutput(InputSerializer):
    undo_token = serializers.CharField(allow_null=True)


class InboxReadAll(APIView):
    permission_classes = [IsAuthenticated]
    permission_code = "auth.self"

    @extend_schema(request=InboxUndoOption, responses={200: InboxBulkStateOutput, 204: None})
    def post(self, request: Request) -> Response:
        with_undo = data_for(InboxUndoOption, request)["with_undo"]
        token = mark_all_in_app_read(cast(User, request.user), with_undo=with_undo)
        if with_undo:
            return Response({"undo_token": token}, headers={"Cache-Control": "no-store"})
        return Response(status=204)


class InboxArchiveState(APIView):
    permission_classes = [IsAuthenticated]
    permission_code = "auth.self"
    archived = True

    @extend_schema(request=None, responses={204: None})
    def post(self, request: Request, message_id: UUID) -> Response:
        change_in_app_state(
            cast(User, request.user), [message_id], field="archived_at", enabled=self.archived
        )
        return Response(status=204)


class InboxBulkSelection(InboxUndoOption):
    message_ids = serializers.ListField(child=serializers.UUIDField(), min_length=1, max_length=50)


class InboxUndoToken(InputSerializer):
    undo_token = serializers.CharField(max_length=16000)


class InboxBulkState(APIView):
    permission_classes = [IsAuthenticated]
    permission_code = "auth.self"
    field: InboxStateField = "archived_at"
    enabled = True

    @extend_schema(request=InboxBulkSelection, responses={200: InboxBulkStateOutput, 204: None})
    def post(self, request: Request) -> Response:
        data = data_for(InboxBulkSelection, request)
        user = cast(User, request.user)
        _messages, changes = change_in_app_state(
            user, data["message_ids"], field=self.field, enabled=self.enabled
        )
        if data["with_undo"]:
            token = sign_in_app_undo(user, self.field, changes) if changes else None
            return Response({"undo_token": token}, headers={"Cache-Control": "no-store"})
        return Response(status=204)


class InboxUndoUnavailable(APIException):
    status_code = 409
    default_detail = _("These notifications changed after the original action.")
    default_code = "inbox_undo_conflict"


class InboxBulkUndo(APIView):
    permission_classes = [IsAuthenticated]
    permission_code = "auth.self"

    @extend_schema(request=InboxUndoToken, responses={204: None, 409: None})
    def post(self, request: Request) -> Response:
        data = data_for(InboxUndoToken, request)
        try:
            undo_in_app_change(cast(User, request.user), data["undo_token"])
        except InboxUndoConflict as exc:
            raise InboxUndoUnavailable from exc
        return Response(status=204)
