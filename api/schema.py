"""Validate, filter and present records against a dataset's field specs."""

import hashlib
import hmac
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from django.conf import settings
from django.db.models import QuerySet
from django.http import QueryDict
from rest_framework.exceptions import ValidationError

from .config import DatasetSpec, FieldSpec, FieldType
from .models import Record

NUMERIC_TYPES = {FieldType.INTEGER, FieldType.NUMBER}

# Query parameter suffix -> ORM lookup, per field type. "" is the bare field name.
LOOKUPS: dict[FieldType, dict[str, str]] = {
    FieldType.INTEGER: {"": "exact", "gte": "gte", "lte": "lte"},
    FieldType.NUMBER: {"": "exact", "gte": "gte", "lte": "lte"},
    FieldType.DATE: {"": "exact", "gte": "gte", "lte": "lte"},
    FieldType.STRING: {"": "iexact", "icontains": "icontains"},
    FieldType.CHOICE: {"": "exact"},
}


def coerce(spec: FieldSpec, value: Any) -> Any:
    """Convert a value to the field's type. Raise ValueError if it doesn't fit."""
    if isinstance(value, dict | list | bool):
        raise ValueError("must be a single value")
    match spec.type:
        case FieldType.INTEGER:
            number = float(value)
            if not number.is_integer():
                raise ValueError("must be a whole number")
            return int(number)
        case FieldType.NUMBER:
            return float(value)
        case FieldType.DATE:
            text = str(value)
            try:
                return date.fromisoformat(text).isoformat()
            except ValueError:
                return datetime.fromisoformat(text).date().isoformat()
        case FieldType.CHOICE:
            if str(value) not in spec.choices:
                raise ValueError(f"must be one of {', '.join(spec.choices)}")
            return str(value)
        case FieldType.STRING:
            text = str(value).strip()
            if not text:
                raise ValueError("must not be empty")
            return text


def validate_data(dataset: DatasetSpec, data: Any) -> dict[str, Any]:
    """Return the data with each value converted to its field's type, or raise ValidationError."""
    if not isinstance(data, dict):
        raise ValidationError({"data": "Must be an object."})
    errors: dict[str, str] = {}
    cleaned: dict[str, Any] = {}
    for name in data.keys() - dataset.fields.keys():
        errors[name] = "Unknown field."
    for name, spec in dataset.fields.items():
        value = data.get(name)
        if value is None or value == "":
            if spec.required:
                errors[name] = "This field is required."
            continue
        try:
            cleaned[name] = coerce(spec, value)
        except (TypeError, ValueError) as exc:
            errors[name] = f"Invalid {spec.type}: {exc}."
    if errors:
        raise ValidationError({"data": errors})
    return cleaned


def visible_fields(dataset: DatasetSpec, identifiable: bool) -> dict[str, FieldSpec]:
    return {
        name: spec for name, spec in dataset.fields.items() if identifiable or not spec.identifying
    }


@dataclass(frozen=True)
class FilterParam:
    field: str
    lookup: str
    spec: FieldSpec


def filter_params(dataset: DatasetSpec, identifiable: bool) -> dict[str, FilterParam]:
    params = {}
    for name, spec in visible_fields(dataset, identifiable).items():
        for suffix, lookup in LOOKUPS[spec.type].items():
            param = f"{name}__{suffix}" if suffix else name
            params[param] = FilterParam(name, lookup, spec)
    return params


def describe_filters(dataset: DatasetSpec, identifiable: bool) -> list[dict[str, Any]]:
    return [
        {"param": param, "field": f.field, "lookup": f.lookup, "type": f.spec.type}
        | ({"choices": list(f.spec.choices)} if f.spec.choices else {})
        for param, f in filter_params(dataset, identifiable).items()
    ]


def apply_filters(
    records: QuerySet[Record],
    dataset: DatasetSpec,
    query: QueryDict,
    identifiable: bool,
    reserved: frozenset[str],
) -> QuerySet[Record]:
    """Filter records by the query parameters. Raise ValidationError on an unknown or bad one.

    A misspelt filter would otherwise be ignored and return unfiltered results.
    """
    allowed = filter_params(dataset, identifiable)
    errors: dict[str, str] = {}
    # Exact matches run as one JSON containment test, which the GIN index on data serves.
    contains: dict[str, Any] = {}
    lookups: dict[str, Any] = {}
    for param in query:
        if param in reserved:
            continue
        if param not in allowed:
            errors[param] = "Unknown filter."
            continue
        f = allowed[param]
        try:
            value = coerce(f.spec, query[param])
        except (TypeError, ValueError) as exc:
            errors[param] = f"Invalid {f.spec.type}: {exc}."
            continue
        if f.lookup == "exact":
            contains[f.field] = value
        else:
            lookups[f"data__{f.field}__{f.lookup}"] = value
    if errors:
        raise ValidationError(errors)
    if contains:
        records = records.filter(data__contains=contains)
    return records.filter(**lookups)


def pseudonym(record: Record) -> str:
    """Return a keyed hash of the record's identity.

    A plain hash of a short ID can be reversed by hashing every candidate ID.
    """
    message = f"{record.dataset}:{record.source}:{record.record_id}".encode()
    return hmac.new(settings.ANONYMIZATION_KEY.encode(), message, hashlib.sha256).hexdigest()


def present(record: Record, dataset: DatasetSpec, identifiable: bool) -> dict[str, Any]:
    fields = visible_fields(dataset, identifiable)
    data = {name: value for name, value in record.data.items() if name in fields}
    if identifiable:
        return {
            "id": record.pk,
            "record_id": record.record_id,
            "source": record.source,
            "data": data,
            "created_at": record.created_at,
            "updated_at": record.updated_at,
        }
    return {"id": pseudonym(record), "source": record.source, "data": data}
