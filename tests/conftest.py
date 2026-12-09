import secrets
from pathlib import Path

import pytest
from django.core.cache import cache
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from federated_gateway.api.config import get_config
from federated_gateway.api.models import CustomUser, Record

TEST_CONFIG = Path(__file__).parent / "gateway.yaml"
# Generated per run, so no fixed credential lives in the repo.
PASSWORD = secrets.token_urlsafe(16)


@pytest.fixture(autouse=True)
def _gateway_config(settings):
    settings.GATEWAY_CONFIG_PATH = str(TEST_CONFIG)
    settings.SOURCE_URL_REQUIRE_HTTPS = True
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


def patient(patient_id: str, name: str, age: int, gender: str, diagnosis: str, **extra) -> Record:
    data = {
        "patient_id": patient_id,
        "name": name,
        "age": age,
        "gender": gender,
        "diagnosis": diagnosis,
        **extra,
    }
    return Record.objects.create(
        dataset="patients", source="hospital-a", record_id=patient_id, data=data
    )


@pytest.fixture
def patients(db):
    return [
        patient("P1", "Alice Example", 30, "female", "Flu", admitted_on="2024-01-10"),
        patient("P2", "Bob Example", 50, "male", "Cough", admitted_on="2024-06-01"),
        patient("P3", "Carol Example", 70, "female", "Flu", admitted_on="2024-09-15"),
        patient("P4", "Dan Example", 40, "female", "flu"),
    ]
