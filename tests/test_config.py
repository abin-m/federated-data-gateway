from pathlib import Path
from typing import Any

import pytest
from django.core.management import call_command
from django.core.management.base import SystemCheckError
from pydantic import ValidationError

from federated_gateway.api.config import GatewayConfig, load_config

EXAMPLES = sorted((Path(__file__).parent.parent / "federated_gateway" / "examples").glob("*.yaml"))

BASE: dict[str, Any] = {
    "roles": ["admin", "viewer"],
    "datasets": {
        "things": {
            "title": "Things",
            "record_id_field": "id",
            "fields": {"id": {"type": "string"}},
        }
    },
}


def with_dataset(**changes):
    dataset = {**BASE["datasets"]["things"], **changes}
    return {**BASE, "datasets": {"things": dataset}}


@pytest.mark.parametrize("path", EXAMPLES, ids=lambda p: p.name)
def test_examples_are_valid(path):
    assert load_config(path).datasets


def test_base_is_valid():
    GatewayConfig.model_validate(BASE)


@pytest.mark.parametrize(
    "config",
    [
        {**BASE, "signup_roles": ["superuser"]},
        with_dataset(identifiable_roles=["nobody"]),
        with_dataset(record_id_field="missing"),
        with_dataset(fields={"id": {"type": "string", "required": False}}),
        with_dataset(fields={"id": {"type": "choice"}}),
        with_dataset(fields={"id": {"type": "string", "choices": ["a"]}}),
        with_dataset(fields={"id": {"type": "uuid"}}),
        with_dataset(fields={"id": {"type": "string", "colour": "red"}}),
        with_dataset(sources={"s": {"name": "S", "url": "https://s.example", "field_map": {}}}),
        with_dataset(
            sources={
                "s": {"name": "S", "url": "https://s.example", "field_map": {"id": "a", "x": "b"}}
            }
        ),
        with_dataset(
            sources={
                "Bad Slug": {"name": "S", "url": "https://s.example", "field_map": {"id": "a"}}
            }
        ),
        with_dataset(sources={"s": {"name": "S", "url": "not a url", "field_map": {"id": "a"}}}),
        {**BASE, "datasets": {"Bad Slug": BASE["datasets"]["things"]}},
    ],
)
def test_invalid_configs_are_rejected(config):
    with pytest.raises(ValidationError):
        GatewayConfig.model_validate(config)


def test_system_check_reports_bad_config(settings, tmp_path):
    bad = tmp_path / "bad.yaml"
    bad.write_text("roles: [admin]\ndatasets: {x: {title: X}}\n")
    settings.GATEWAY_CONFIG_PATH = str(bad)
    with pytest.raises(SystemCheckError, match="gateway.E001"):
        call_command("check")


def test_system_check_reports_missing_config(settings, tmp_path):
    settings.GATEWAY_CONFIG_PATH = str(tmp_path / "missing.yaml")
    with pytest.raises(SystemCheckError, match="gateway.E001"):
        call_command("check")
