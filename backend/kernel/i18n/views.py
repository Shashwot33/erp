from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from kernel.accounts.serializers import InputSerializer
from kernel.accounts.views import data_for
from kernel.i18n.calendars import convert_date
from kernel.settings.services import preferred_calendar


class CalendarInput(InputSerializer):
    date = serializers.CharField(max_length=10)
    source = serializers.ChoiceField(choices=["AD", "BS"])  # type: ignore[assignment]


class CalendarOutput(InputSerializer):
    ad = serializers.DateField()
    bs = serializers.CharField()
    preferred_calendar = serializers.ChoiceField(choices=["AD", "BS"])


class DateConvert(APIView):
    permission_classes = [IsAuthenticated]
    permission_code = "auth.self"

    @extend_schema(request=CalendarInput, responses=CalendarOutput)
    def post(self, request: Request) -> Response:
        data = data_for(CalendarInput, request)
        dates = convert_date(data["date"], data["source"])
        return Response(
            {"ad": dates.ad.isoformat(), "bs": dates.bs, "preferred_calendar": preferred_calendar()}
        )
