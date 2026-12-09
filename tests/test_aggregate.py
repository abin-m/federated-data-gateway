import pytest

from .conftest import client_for, patient

pytestmark = pytest.mark.django_db

URL = "/api/datasets/patients/aggregate/"


def test_count_and_metrics(patients):
    body = client_for("doctor").get(URL, {"avg": "age", "min": "age", "max": "age"}).json()
    assert body == {"count": 4, "avg": {"age": 47.5}, "min": {"age": 30.0}, "max": {"age": 70.0}}


def test_filters_apply(patients):
    body = client_for("doctor").get(URL, {"gender": "female", "avg": "age"}).json()
    assert body == {"count": 3, "avg": {"age": 140 / 3}}


def test_group_by_with_metrics(patients):
    body = client_for("doctor").get(URL, {"group_by": "gender", "avg": "age"}).json()
    assert body["groups"] == [
        {"value": "female", "count": 3, "avg": {"age": 140 / 3}},
        {"value": "male", "count": 1, "avg": {"age": 50.0}},
    ]
    assert body["suppressed_groups"] == 0


def test_anonymized_role_gets_small_groups_suppressed(patients):
    body = client_for("researcher").get(URL, {"group_by": "gender"}).json()
    assert body["groups"] == [{"value": "female", "count": 3}]
    assert body["suppressed_groups"] == 1


def test_anonymized_role_gets_small_totals_suppressed(patients):
    body = client_for("researcher").get(URL, {"gender": "male", "avg": "age"}).json()
    assert body == {"count": None, "suppressed": True}


@pytest.mark.parametrize(
    ("role", "params"),
    [
        ("researcher", {"group_by": "name"}),
        ("doctor", {"group_by": "missing"}),
        ("doctor", {"avg": "diagnosis"}),
        ("doctor", {"avg": "age,missing"}),
        ("researcher", {"name": "Alice"}),
    ],
)
def test_bad_aggregate_params(patients, role, params):
    assert client_for(role).get(URL, params).status_code == 400


def test_group_by_integer(db):
    for i, age in enumerate([30, 30, 40]):
        patient(f"P{i}", "X", age, "male", "Flu")
    groups = client_for("doctor").get(URL, {"group_by": "age"}).json()["groups"]
    assert groups == [{"value": "30", "count": 2}, {"value": "40", "count": 1}]
