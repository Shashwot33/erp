from decimal import Decimal
from typing import cast
from uuid import UUID

from drf_spectacular.utils import extend_schema
from kernel.accounts.models import User
from kernel.accounts.serializers import InputSerializer
from kernel.accounts.views import data_for
from kernel.rbac.permissions import RequiresPermission
from rest_framework import serializers
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from packs.school.academics.views import IdOutput
from packs.school.transport import selectors, services


class BusInput(InputSerializer):
    code = serializers.SlugField(max_length=50)
    name = serializers.CharField(max_length=100)
    operator_id = serializers.UUIDField()


class RiderInput(InputSerializer):
    student_id = serializers.UUIDField()
    stop = serializers.CharField(max_length=120)


class PositionInput(InputSerializer):
    latitude = serializers.DecimalField(
        max_digits=8, decimal_places=6, min_value=Decimal(-90), max_value=Decimal(90)
    )
    longitude = serializers.DecimalField(
        max_digits=9, decimal_places=6, min_value=Decimal(-180), max_value=Decimal(180)
    )
    captured_at = serializers.DateTimeField()


class TransportView(APIView):
    permission_classes = [RequiresPermission]

    def initial(self, request: Request, *args: object, **kwargs: object) -> None:
        super().initial(request, *args, **kwargs)
        if not selectors.enabled():
            raise NotFound()


class BusRegister(TransportView):
    permission_code = "school.transport.manage"

    @extend_schema(request=BusInput, responses={200: IdOutput})
    def post(self, request: Request) -> Response:
        bus = services.register_bus(**data_for(BusInput, request))
        return Response({"id": bus.pk})


class RiderAssign(TransportView):
    permission_code = "school.transport.manage"

    @extend_schema(request=RiderInput, responses={200: IdOutput})
    def post(self, request: Request, bus_id: UUID) -> Response:
        rider = services.assign_rider(bus_id, **data_for(RiderInput, request))
        return Response({"id": rider.pk})


class TripStart(TransportView):
    permission_code = "school.transport.report"

    @extend_schema(request=None, responses={200: IdOutput})
    def post(self, request: Request, bus_id: UUID) -> Response:
        trip = services.start_trip(cast(User, request.user), bus_id)
        return Response({"id": trip.pk})


class TripFinish(TransportView):
    permission_code = "school.transport.report"

    @extend_schema(request=None, responses={204: None})
    def post(self, request: Request, trip_id: UUID) -> Response:
        services.finish_trip(cast(User, request.user), trip_id)
        return Response(status=204)


class PositionReport(TransportView):
    permission_code = "school.transport.report"

    @extend_schema(request=PositionInput, responses={204: None})
    def post(self, request: Request, trip_id: UUID) -> Response:
        services.report_position(
            cast(User, request.user), trip_id, **data_for(PositionInput, request)
        )
        return Response(status=204)
