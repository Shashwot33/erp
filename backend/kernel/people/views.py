from typing import Any, cast
from uuid import UUID

from django.db.models import QuerySet
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import generics, status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from kernel.accounts.views import data_for
from kernel.audit.services import record
from kernel.people import selectors, services
from kernel.people.models import District, Person
from kernel.people.serializers import (
    ContactInput,
    ContactOutput,
    DistrictOutput,
    DuplicateInput,
    PersonInput,
    PersonOutput,
)
from kernel.rbac.permissions import RequiresPermission


class PersonList(generics.ListCreateAPIView[Person]):
    permission_classes = [RequiresPermission]
    serializer_class = PersonOutput

    @property
    def permission_code(self) -> str:
        return "people.write" if self.request.method == "POST" else "people.read"

    def get_queryset(self) -> QuerySet[Person]:
        return selectors.people(self.request.query_params.get("q", "")[:100])

    @extend_schema(parameters=[OpenApiParameter("q", str)])
    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        record("read_sensitive", "people.person")
        return super().get(request, *args, **kwargs)

    @extend_schema(request=PersonInput, responses={201: PersonOutput})
    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        person = services.create_person(data_for(PersonInput, request))
        return Response(PersonOutput(person).data, status=status.HTTP_201_CREATED)


class PersonDetail(APIView):
    permission_classes = [RequiresPermission]

    @property
    def permission_code(self) -> str:
        return "people.write" if self.request.method == "PATCH" else "people.read"

    @extend_schema(responses=PersonOutput)
    def get(self, request: Request, person_id: UUID) -> Response:
        person = selectors.people().get(pk=person_id)
        record("read_sensitive", "people.person", person_id)
        return Response(PersonOutput(person).data)

    @extend_schema(request=PersonInput, responses=PersonOutput)
    def patch(self, request: Request, person_id: UUID) -> Response:
        payload = PersonInput(data=request.data, partial=True)
        payload.is_valid(raise_exception=True)
        person = services.update_person(person_id, cast(dict[str, Any], payload.validated_data))
        return Response(PersonOutput(person).data)


class PersonDuplicates(APIView):
    permission_classes = [RequiresPermission]
    permission_code = "people.read"

    @extend_schema(request=DuplicateInput, responses=PersonOutput(many=True))
    def post(self, request: Request) -> Response:
        matches = selectors.duplicates(**data_for(DuplicateInput, request))
        record("read_sensitive", "people.person")
        return Response(PersonOutput(matches, many=True).data)


class PersonContacts(APIView):
    permission_classes = [RequiresPermission]

    @property
    def permission_code(self) -> str:
        return "people.write" if self.request.method == "POST" else "people.read"

    @extend_schema(responses=ContactOutput(many=True))
    def get(self, request: Request, person_id: UUID) -> Response:
        person = selectors.people().get(pk=person_id)
        record("read_sensitive", "people.personcontact", person_id)
        return Response(ContactOutput(person.contacts.filter(is_void=False), many=True).data)

    @extend_schema(request=ContactInput, responses={201: ContactOutput})
    def post(self, request: Request, person_id: UUID) -> Response:
        contact = services.add_contact(person_id, **data_for(ContactInput, request))
        return Response(ContactOutput(contact).data, status=status.HTTP_201_CREATED)


class DistrictList(generics.ListAPIView[District]):
    permission_classes = [RequiresPermission]
    permission_code = "people.read"
    serializer_class = DistrictOutput
    pagination_class = None
    queryset = District.objects.select_related("province").order_by("province_id", "name")
