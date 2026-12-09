import pytest
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework.test import APIClient

from federated_gateway.api.models import CustomUser

from .conftest import PASSWORD

pytestmark = pytest.mark.django_db


def signup(role: str, password: str = PASSWORD):
    return APIClient().post(
        "/api/signup/", {"email": "alice@example.com", "password": password, "role": role}
    )


@pytest.mark.parametrize("role", ["researcher", "official"])
def test_signup_allows_anonymized_roles(role):
    assert signup(role).status_code == 201
    assert CustomUser.objects.get(email="alice@example.com").role == role


@pytest.mark.parametrize("role", ["admin", "doctor", "outsider", "superuser"])
def test_signup_refuses_privileged_roles(role):
    assert signup(role).status_code == 400
    assert not CustomUser.objects.exists()


def test_signup_enforces_password_rules():
    response = signup("researcher", password="short")
    assert response.status_code == 400
    assert not CustomUser.objects.exists()


def test_login_refresh_logout_flow():
    signup("researcher")
    client = APIClient()
    tokens = client.post("/api/login/", {"email": "alice@example.com", "password": PASSWORD}).json()
    assert {"access", "refresh"} <= tokens.keys()

    refreshed = client.post("/api/token/refresh/", {"refresh": tokens["refresh"]})
    assert refreshed.status_code == 200
    new_refresh = refreshed.json()["refresh"]

    # The old refresh token is blacklisted after rotation.
    assert client.post("/api/token/refresh/", {"refresh": tokens["refresh"]}).status_code == 401

    assert client.post("/api/logout/", {"refresh": new_refresh}).status_code == 200
    assert client.post("/api/token/refresh/", {"refresh": new_refresh}).status_code == 401


def test_login_rejects_wrong_password():
    signup("researcher")
    response = APIClient().post("/api/login/", {"email": "alice@example.com", "password": "nope"})
    assert response.status_code == 401


def test_login_rejects_inactive_user():
    signup("researcher")
    CustomUser.objects.filter(email="alice@example.com").update(is_active=False)
    response = APIClient().post("/api/login/", {"email": "alice@example.com", "password": PASSWORD})
    assert response.status_code == 401


def test_login_is_throttled():
    client = APIClient()
    codes = [
        client.post("/api/login/", {"email": "x@example.com", "password": "x"}).status_code
        for _ in range(11)
    ]
    assert codes == [401] * 10 + [429]


def test_admin_form_rejects_unknown_role():
    user = CustomUser(email="bob@example.com", username="bob@example.com", role="wizard")
    user.set_password(PASSWORD)
    with pytest.raises(DjangoValidationError, match="Unknown role"):
        user.full_clean()


def test_health_is_public():
    response = APIClient().get("/healthz/")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
