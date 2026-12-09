from drf_spectacular.utils import extend_schema
from kernel.accounts.demo import available, host_allowed
from kernel.accounts.serializers import InputSerializer
from kernel.accounts.services import new_session
from kernel.accounts.views import data_for
from rest_framework import serializers
from rest_framework.exceptions import NotFound
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from packs.school.pilot.demo import DEMO_ENTRY_ROLES, demo_user


class DemoRoleInput(InputSerializer):
    role = serializers.ChoiceField(choices=DEMO_ENTRY_ROLES)


class DemoRoleOutput(InputSerializer):
    access = serializers.CharField()
    refresh = serializers.CharField()


class DemoRoleSwitch(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    permission_code = "auth.public"

    @extend_schema(request=DemoRoleInput, responses=DemoRoleOutput)
    def post(self, request: Request) -> Response:
        if not available() or not host_allowed(request.get_host()):
            raise NotFound()
        user = demo_user(data_for(DemoRoleInput, request)["role"])
        return Response(new_session(user, "Demo role switch", demo=True))
