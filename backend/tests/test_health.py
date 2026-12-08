from collections.abc import Generator
from unittest.mock import patch

import pytest
from django.test import Client
from redis.exceptions import ConnectionError


@pytest.mark.django_db
def test_health_with_postgres_and_redis(client: Client) -> None:
    response = client.get("/api/v1/health/")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.fixture
def unavailable_redis() -> Generator[None, None, None]:
    with patch("config.health.cache.set", side_effect=ConnectionError):
        yield


@pytest.mark.django_db
def test_health_when_redis_is_unavailable(client: Client, unavailable_redis: None) -> None:
    response = client.get("/api/v1/health/")
    assert response.status_code == 503
    assert response.json() == {"status": "unavailable"}


def test_health_when_database_is_unavailable(client: Client) -> None:
    with (
        patch("config.health.check_database", return_value=False),
        patch("config.health.check_cache", return_value=True),
    ):
        response = client.get("/api/v1/health/")
    assert response.status_code == 503
