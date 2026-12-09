import secrets
from pathlib import Path

import pytest
from django.core.cache import cache
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from api.config import get_config
from api.models import CustomUser

TEST_CONFIG = Path(__file__).parent / "gateway.yaml"
# Generated per run, so no fixed credential lives in the repo.
PASSWORD = secrets.token_urlsafe(16)


@pytest.fixture(autouse=True)
def _gateway_config(settings):
    settings.GATEWAY_CONFIG_PATH = str(TEST_CONFIG)
    yield
    get_config.cache_clear()


@pytest.fixture(autouse=True)
def _reset_throttles():
    # Throttle counts live in the cache, so clear it to keep tests independent.
    cache.clear()


def make_user(role: str) -> CustomUser:
    email = f"{role}@example.com"
    return CustomUser.objects.create_user(username=email, email=email, password=PASSWORD, role=role)


def client_for(role: str | None) -> APIClient:
    client = APIClient()
    if role is not None:
        token = RefreshToken.for_user(make_user(role)).access_token
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    return client
