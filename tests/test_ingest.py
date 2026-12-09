import pytest
import requests
import responses
from django.core.management import CommandError, call_command

from federated_gateway.api.models import Record, SyncRun

from .conftest import client_for

pytestmark = pytest.mark.django_db

URL_A = "https://hospital-a.example/api/"
SYNC_A = "/api/datasets/patients/sources/hospital-a/sync/"


def item(pid, age=40, sex="female", condition="Flu", **extra):
    return {
        "id": pid,
        "person": {"name": f"Name {pid}", "age": age, "sex": sex},
        "condition": condition,
        **extra,
    }


@pytest.fixture(autouse=True)
def _token(monkeypatch):
    monkeypatch.setenv("HOSPITAL_A_TOKEN", "Bearer test-token")


@responses.activate
def test_sync_maps_coerces_and_rejects():
    responses.get(
        URL_A,
        json={
            "data": {
                "records": [
                    item("P1", age="45", admitted="2024-03-01T09:30:00"),
                    item("P2", sex="unknown"),
                    item("P3", age="old"),
                    {"id": "P4"},
                ]
            }
        },
        match=[responses.matchers.header_matcher({"Authorization": "Bearer test-token"})],
    )
    response = client_for("admin").post(SYNC_A)
    assert response.status_code == 200
    body = response.json()
    assert (body["status"], body["fetched"], body["created"], body["rejected"]) == (
        "succeeded",
        4,
        1,
        3,
    )
    record = Record.objects.get(dataset="patients", source="hospital-a", record_id="P1")
    assert record.data == {
        "patient_id": "P1",
        "name": "Name P1",
        "age": 45,
        "gender": "female",
        "diagnosis": "Flu",
        "admitted_on": "2024-03-01",
    }


@responses.activate
def test_second_sync_updates_records():
    responses.get(URL_A, json={"data": {"records": [item("P1")]}})
    responses.get(URL_A, json={"data": {"records": [item("P1", age=41), item("P2")]}})
    client = client_for("admin")
    client.post(SYNC_A)
    body = client.post(SYNC_A).json()
    assert (body["created"], body["updated"]) == (1, 1)
    assert Record.objects.get(record_id="P1").data["age"] == 41


@responses.activate
@pytest.mark.parametrize(
    "mock",
    [
        {"status": 500},
        {"body": "not json"},
        {"json": {"data": {}}},
        {"json": [item("P1")]},
        {"body": requests.ConnectionError("down")},
        {"body": requests.Timeout("slow")},
        {"status": 302, "headers": {"Location": "http://169.254.169.254/"}},
    ],
)
def test_failed_fetch_is_recorded_as_bad_gateway(mock):
    responses.get(URL_A, **mock)
    response = client_for("admin").post(SYNC_A)
    assert response.status_code == 502
    run = SyncRun.objects.get()
    assert run.status == SyncRun.Status.FAILED
    assert run.error
    assert run.finished_at is not None


def test_missing_header_env_var_fails(monkeypatch):
    monkeypatch.delenv("HOSPITAL_A_TOKEN")
    body = client_for("admin").post(SYNC_A).json()
    assert body["status"] == "failed"
    assert "HOSPITAL_A_TOKEN" in body["error"]


def test_http_source_is_refused_when_https_required():
    body = client_for("admin").post("/api/datasets/patients/sources/hospital-b/sync/").json()
    assert "https" in body["error"]


@responses.activate
def test_http_source_allowed_when_https_not_required(settings):
    settings.SOURCE_URL_REQUIRE_HTTPS = False
    responses.get(
        "http://hospital-b.example/",
        json=[{"id": "B1", "name": "N", "age": 3, "sex": "male", "dx": "Flu"}],
    )
    body = client_for("admin").post("/api/datasets/patients/sources/hospital-b/sync/").json()
    assert body["created"] == 1


@pytest.mark.parametrize("role", ["doctor", "researcher"])
def test_only_admins_sync_and_list_sources(role):
    client = client_for(role)
    assert client.post(SYNC_A).status_code == 403
    assert client.get("/api/datasets/patients/sources/").status_code == 403


def test_unknown_source_is_404():
    response = client_for("admin").post("/api/datasets/patients/sources/nope/sync/")
    assert response.status_code == 404


@responses.activate
def test_source_list_shows_last_sync():
    responses.get(URL_A, json={"data": {"records": [item("P1")]}})
    client = client_for("admin")
    client.post(SYNC_A)
    sources = client.get("/api/datasets/patients/sources/").json()["sources"]
    assert [(s["slug"], (s["last_sync"] or {}).get("created")) for s in sources] == [
        ("hospital-a", 1),
        ("hospital-b", None),
    ]


@responses.activate
def test_sync_command(settings):
    settings.SOURCE_URL_REQUIRE_HTTPS = False
    responses.get(URL_A, json={"data": {"records": [item("P1")]}})
    responses.get("http://hospital-b.example/", status=500)
    with pytest.raises(CommandError, match="1 sources failed"):
        call_command("sync_sources", "patients")
    assert Record.objects.count() == 1


def test_sync_command_rejects_unknown_dataset():
    with pytest.raises(CommandError, match="Unknown datasets: nope"):
        call_command("sync_sources", "nope")


def test_sync_command_with_no_sources_succeeds(capsys):
    call_command("sync_sources", "budgets")


@pytest.mark.parametrize(("enabled", "code"), [(True, 200), (False, 404)])
def test_mock_source_follows_setting(settings, enabled, code):
    settings.ENABLE_MOCK_SOURCE = enabled
    assert client_for(None).get("/api/mock-source/").status_code == code
