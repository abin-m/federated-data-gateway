"""Counts and metrics over a dataset's records."""

from collections.abc import Mapping
from typing import Any

from django.db.models import Avg, Count, FloatField, Max, Min, QuerySet
from django.db.models.fields.json import KeyTextTransform
from django.db.models.functions import Cast
from rest_framework.exceptions import ValidationError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from .. import schema
from ..access import Access
from ..config import DatasetSpec, FieldType
from ..models import Record
from .datasets import get_dataset

METRICS = {"avg": Avg, "min": Min, "max": Max}
AGGREGATE_PARAMS = frozenset({"group_by", *METRICS})


def _metric_fields(request: Request, spec: DatasetSpec, identifiable: bool) -> dict[str, list[str]]:
    visible = schema.visible_fields(spec, identifiable)
    metrics: dict[str, list[str]] = {}
    for metric in METRICS:
        names = [n for n in request.query_params.get(metric, "").split(",") if n]
        for name in names:
            if name not in visible or visible[name].type not in schema.NUMERIC_TYPES:
                raise ValidationError({metric: f"{name!r} is not a numeric field."})
        metrics[metric] = names
    return metrics


def _metric_expressions(metrics: dict[str, list[str]]) -> dict[str, Any]:
    return {
        f"{metric}__{name}": METRICS[metric](Cast(KeyTextTransform(name, "data"), FloatField()))
        for metric, names in metrics.items()
        for name in names
    }


def _nest_metrics(row: Mapping[str, Any], metrics: dict[str, list[str]]) -> dict[str, Any]:
    return {
        metric: {name: row[f"{metric}__{name}"] for name in names}
        for metric, names in metrics.items()
        if names
    }


class AggregateView(APIView):
    """Count matching records, with optional numeric metrics and a group_by field.

    For anonymized roles, groups smaller than the dataset's min_group_size are left out.
    """

    def get(self, request: Request, dataset: str) -> Response:
        spec, access = get_dataset(request, dataset)
        identifiable = access is Access.IDENTIFIABLE
        records = schema.apply_filters(
            Record.objects.filter(dataset=dataset),
            spec,
            request.query_params,
            identifiable,
            reserved=AGGREGATE_PARAMS,
        )
        metrics = _metric_fields(request, spec, identifiable)
        expressions = _metric_expressions(metrics)
        min_size = 1 if identifiable else spec.min_group_size

        totals = records.aggregate(count=Count("id"), **expressions)
        if totals["count"] < min_size:
            return Response({"count": None, "suppressed": True})
        body: dict[str, Any] = {"count": totals["count"], **_nest_metrics(totals, metrics)}

        group_by = request.query_params.get("group_by")
        if group_by:
            body |= self._groups(records, spec, identifiable, group_by, metrics, min_size)
        return Response(body)

    def _groups(
        self,
        records: QuerySet[Record],
        spec: DatasetSpec,
        identifiable: bool,
        group_by: str,
        metrics: dict[str, list[str]],
        min_size: int,
    ) -> dict[str, Any]:
        visible = schema.visible_fields(spec, identifiable)
        if group_by not in visible or visible[group_by].type == FieldType.NUMBER:
            raise ValidationError({"group_by": f"Cannot group by {group_by!r}."})
        rows = (
            records.annotate(value=KeyTextTransform(group_by, "data"))
            .values("value")
            .annotate(count=Count("id"), **_metric_expressions(metrics))
            .order_by("-count", "value")
        )
        groups = [
            {"value": row["value"], "count": row["count"], **_nest_metrics(row, metrics)}
            for row in rows
            if row["count"] >= min_size
        ]
        return {"groups": groups, "suppressed_groups": len(rows) - len(groups)}
