import pytest

from federated_gateway.api.models import Record
from federated_gateway.api.schema import pseudonym

from .conftest import client_for

pytestmark = pytest.mark.django_db

URL = "/api/datasets/patients/records/"


@pytest.mark.parametrize(("role", "code"), [(None, 401), ("outsider", 404), ("doctor", 200)])
def test_record_list_access(patients, role, code):
    assert client_for(role).get(URL).status_code == code


def test_unknown_dataset_is_404():
    assert client_for("admin").get("/api/datasets/nope/records/").status_code == 404


def test_identifiable_role_sees_full_records(patients):
    body = client_for("doctor").get(URL).json()
    assert body["count"] == 4
    first = body["results"][0]
    assert first["record_id"] == "P1"
    assert first["data"]["name"] == "Alice Example"


def test_anonymized_role_sees_pseudonyms_and_no_identifying_fields(patients):
    first = client_for("researcher").get(URL).json()["results"][0]
    assert first["id"] == pseudonym(patients[0])
    assert "record_id" not in first
    assert set(first["data"]) == {"age", "gender", "diagnosis", "admitted_on"}


def test_pseudonym_depends_on_key(settings, patients):
    before = pseudonym(patients[0])
    settings.ANONYMIZATION_KEY = "another-key"
    assert pseudonym(patients[0]) != before


@pytest.mark.parametrize(
    ("params", "expected"),
    [
        ({"age__gte": 40}, ["P2", "P3", "P4"]),
        ({"age__gte": 40, "age__lte": 60}, ["P2", "P4"]),
        ({"age": "30"}, ["P1"]),
        ({"gender": "male"}, ["P2"]),
        ({"diagnosis": "FLU"}, ["P1", "P3", "P4"]),
        ({"diagnosis__icontains": "oug"}, ["P2"]),
        ({"admitted_on__gte": "2024-06-01"}, ["P2", "P3"]),
        ({"admitted_on": "2024-01-10"}, ["P1"]),
    ],
)
def test_filters(patients, params, expected):
    results = client_for("doctor").get(URL, params).json()["results"]
    assert [r["record_id"] for r in results] == expected


@pytest.mark.parametrize(
    "params",
    [{"name": "Alice Example"}, {"patient_id": "P1"}, {"name__icontains": "a"}, {"salary": "1"}],
)
def test_anonymized_role_cannot_filter_on_identifying_or_unknown_fields(patients, params):
    assert client_for("researcher").get(URL, params).status_code == 400


def test_identifiable_role_can_filter_on_identifying_fields(patients):
    results = client_for("doctor").get(URL, {"name__icontains": "bob"}).json()["results"]
    assert [r["record_id"] for r in results] == ["P2"]


@pytest.mark.parametrize(
    "params", [{"age": "old"}, {"age": "1.5"}, {"admitted_on": "yesterday"}, {"gender": "x"}]
)
def test_bad_filter_values(patients, params):
    assert client_for("doctor").get(URL, params).status_code == 400


def test_dataset_list_shows_access_per_role(patients):
    researcher = client_for("researcher").get("/api/datasets/").json()["datasets"]
    assert [(d["slug"], d["access"]) for d in researcher] == [("patients", "anonymized")]
    assert "name" not in researcher[0]["fields"]
    assert "name__icontains" not in {f["param"] for f in researcher[0]["filters"]}

    official = client_for("official").get("/api/datasets/").json()["datasets"]
    assert [(d["slug"], d["access"]) for d in official] == [
        ("patients", "anonymized"),
        ("budgets", "identifiable"),
    ]
    assert client_for("outsider").get("/api/datasets/").json() == {"datasets": []}


def test_dataset_detail(patients):
    body = client_for("doctor").get("/api/datasets/patients/").json()
    assert body["record_id_field"] == "patient_id"
    assert body["fields"]["gender"] == {"type": "choice", "choices": ["male", "female"]}
    assert client_for("outsider").get("/api/datasets/patients/").status_code == 404


NEW = {
    "patient_id": "P9",
    "name": "Erin Example",
    "age": "61",
    "gender": "female",
    "diagnosis": "Asthma",
}


def test_create_record_coerces_types():
    response = client_for("doctor").post(URL, {"data": NEW}, format="json")
    assert response.status_code == 201
    record = Record.objects.get(record_id="P9")
    assert record.source == ""
    assert record.data["age"] == 61


@pytest.mark.parametrize(
    ("change", "field"),
    [
        ({"age": "old"}, "age"),
        ({"gender": "x"}, "gender"),
        ({"name": ""}, "name"),
        ({"age": None}, "age"),
        ({"age": [1]}, "age"),
        ({"admitted_on": "13/01/2024"}, "admitted_on"),
        ({"salary": 1}, "salary"),
    ],
)
def test_create_record_validates(change, field):
    response = client_for("doctor").post(URL, {"data": {**NEW, **change}}, format="json")
    assert response.status_code == 400
    assert field in response.json()["data"]


@pytest.mark.parametrize("body", [{"data": "P9"}, [NEW], {}])
def test_create_record_needs_data_object(body):
    response = client_for("doctor").post(URL, body, format="json")
    assert response.status_code == 400


def test_create_duplicate_record_is_rejected():
    client = client_for("doctor")
    client.post(URL, {"data": NEW}, format="json")
    response = client.post(URL, {"data": NEW}, format="json")
    assert response.status_code == 400


def test_anonymized_role_cannot_write_or_read_by_id(patients):
    client = client_for("researcher")
    assert client.post(URL, {"data": NEW}, format="json").status_code == 403
    assert client.get(f"{URL}{patients[0].pk}/").status_code == 403
    assert client.delete(f"{URL}{patients[0].pk}/").status_code == 403


def test_patch_put_delete(patients):
    client = client_for("doctor")
    detail = f"{URL}{patients[0].pk}/"
    assert client.get(detail).json()["data"]["age"] == 30

    patched = client.patch(detail, {"data": {"age": 31}}, format="json")
    assert patched.status_code == 200
    assert patched.json()["data"] == {**patients[0].data, "age": 31}

    put = client.put(detail, {"data": {**NEW, "patient_id": "P1"}}, format="json")
    assert put.json()["data"]["name"] == "Erin Example"

    clash = client.patch(detail, {"data": {"patient_id": "P2"}}, format="json")
    assert clash.status_code == 400
    assert client.patch(detail, {"data": {"age": "x"}}, format="json").status_code == 400

    assert client.delete(detail).status_code == 204
    assert client.get(detail).status_code == 404


def test_record_from_another_dataset_is_404(patients):
    other = Record.objects.create(dataset="budgets", record_id="H", data={})
    response = client_for("doctor").get(f"{URL}{other.pk}/")
    assert response.status_code == 404
