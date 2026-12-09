"""The gateway config: roles, datasets, their fields and their sources.

The config is a YAML file at GATEWAY_CONFIG_PATH, read once per process.
`python manage.py check` validates it.
"""

from enum import StrEnum
from functools import cache
from pathlib import Path
from typing import Annotated, Any, Self

import yaml
from django.conf import settings
from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field, model_validator

Slug = Annotated[str, Field(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", max_length=100)]
FieldName = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]*$", max_length=100)]
Role = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]*$", max_length=50)]


class _Spec(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class FieldType(StrEnum):
    INTEGER = "integer"
    NUMBER = "number"
    STRING = "string"
    DATE = "date"
    CHOICE = "choice"


class FieldSpec(_Spec):
    type: FieldType
    description: str = ""
    required: bool = True
    # Identifying fields are hidden from anonymized roles, and they cannot filter on them.
    identifying: bool = False
    choices: tuple[str, ...] = ()

    @model_validator(mode="after")
    def _check_choices(self) -> Self:
        if (self.type == FieldType.CHOICE) != bool(self.choices):
            raise ValueError("choice fields need choices, and other fields cannot have them")
        return self


class SourceSpec(_Spec):
    name: str
    url: AnyHttpUrl
    # Dotted path to the list of records in the response. Empty means the response is the list.
    records_path: str = ""
    # Dataset field -> dotted path to the value in one source record.
    field_map: dict[FieldName, str]
    # Header name -> name of the environment variable that holds its value.
    headers_from_env: dict[str, str] = {}
    timeout_seconds: float = Field(default=5.0, gt=0, le=60)


class DatasetSpec(_Spec):
    title: str
    description: str = ""
    record_id_field: FieldName
    fields: dict[FieldName, FieldSpec]
    identifiable_roles: tuple[Role, ...] = ()
    anonymized_roles: tuple[Role, ...] = ()
    # Aggregates shown to anonymized roles hide any group smaller than this.
    min_group_size: int = Field(default=5, ge=1)
    sources: dict[Slug, SourceSpec] = {}

    @model_validator(mode="after")
    def _check_fields(self) -> Self:
        if self.record_id_field not in self.fields:
            raise ValueError(f"record_id_field {self.record_id_field!r} is not a field")
        if not self.fields[self.record_id_field].required:
            raise ValueError("record_id_field must be required")
        for slug, source in self.sources.items():
            unknown = set(source.field_map) - set(self.fields)
            if unknown:
                raise ValueError(f"source {slug!r} maps unknown fields: {sorted(unknown)}")
            if self.record_id_field not in source.field_map:
                raise ValueError(f"source {slug!r} must map {self.record_id_field!r}")
        return self


class GatewayConfig(_Spec):
    roles: tuple[Role, ...]
    # Admin roles see every dataset in full and can sync sources.
    admin_roles: tuple[Role, ...] = ("admin",)
    # Roles a user can pick at signup. Leave empty to turn signup off.
    signup_roles: tuple[Role, ...] = ()
    datasets: dict[Slug, DatasetSpec]

    @model_validator(mode="after")
    def _check_roles(self) -> Self:
        known = set(self.roles)
        used = {*self.admin_roles, *self.signup_roles}
        for dataset in self.datasets.values():
            used |= {*dataset.identifiable_roles, *dataset.anonymized_roles}
        unknown = used - known
        if unknown:
            raise ValueError(f"roles used but not listed in roles: {sorted(unknown)}")
        return self

    def dataset(self, slug: str) -> DatasetSpec | None:
        return self.datasets.get(slug)


def load_config(path: Path | str) -> GatewayConfig:
    with Path(path).open(encoding="utf-8") as handle:
        raw: Any = yaml.safe_load(handle)
    return GatewayConfig.model_validate(raw)


@cache
def get_config() -> GatewayConfig:
    return load_config(settings.GATEWAY_CONFIG_PATH)
