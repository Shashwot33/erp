import logging
from uuid import uuid4

from django.core.cache import cache
from django.db import DatabaseError, connection
from drf_spectacular.utils import extend_schema
from redis.exceptions import RedisError
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

logger = logging.getLogger(__name__)


class HealthSerializer(serializers.Serializer[dict[str, str]]):
    status = serializers.ChoiceField(choices=["ok", "unavailable"])


class HealthView(APIView):
    permission_code = "ops.health"
    authentication_classes = []
    permission_classes = [AllowAny]

    @extend_schema(responses={200: HealthSerializer, 503: HealthSerializer})
    def get(self, request: Request) -> Response:
        database_ready = check_database()
        redis_ready = check_cache()
        if database_ready and redis_ready:
            return Response({"status": "ok"})
        return Response({"status": "unavailable"}, status=status.HTTP_503_SERVICE_UNAVAILABLE)


def check_database() -> bool:
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    except DatabaseError:
        logger.warning("Database health check failed", exc_info=True)
        return False
    return True


def check_cache() -> bool:
    key = f"health:{uuid4()}"
    try:
        cache.set(key, "ok", timeout=5)
        cached_value: object = cache.get(key)
        return cached_value == "ok"
    except (RedisError, OSError):
        logger.warning("Redis health check failed", exc_info=True)
        return False
