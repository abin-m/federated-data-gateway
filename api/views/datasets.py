"""Datasets and their records."""

from typing import Any

from django.db import IntegrityError, transaction
from django.http import Http404
from rest_framework import status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from .. import schema
from ..access import Access, dataset_access
from ..config import DatasetSpec, get_config
from ..models import Record
from ..pagination import StandardPagination

PAGINATION_PARAMS = frozenset({"page", "page_size"})


def request_record_data(request: Request) -> Any:
    """Return the body's "data" member, or None if the body is not an object."""
    body = request.data
    return body.get("data") if isinstance(body, dict) else None


def get_dataset(request: Request, slug: str) -> tuple[DatasetSpec, Access]:
    """Return the dataset and the caller's access to it. Raise 404 if they have none."""
    dataset = get_config().dataset(slug)
    if dataset is None:
        raise Http404
    access = dataset_access(request.user, dataset)
    # A dataset the caller cannot see looks the same as one that doesn't exist.
    if access is Access.NONE:
        raise Http404
    return dataset, access


def describe_dataset(slug: str, dataset: DatasetSpec, access: Access) -> dict[str, Any]:
    identifiable = access is Access.IDENTIFIABLE
    return {
        "slug": slug,
        "title": dataset.title,
        "description": dataset.description,
        "access": access.value,
        "record_id_field": dataset.record_id_field if identifiable else None,
        "fields": {
            name: spec.model_dump(exclude_defaults=True)
            for name, spec in schema.visible_fields(dataset, identifiable).items()
        },
        "filters": schema.describe_filters(dataset, identifiable),
        "min_group_size": None if identifiable else dataset.min_group_size,
    }


class DatasetListView(APIView):
    """List the datasets the caller can see."""

    def get(self, request: Request) -> Response:
        datasets = []
        for slug, dataset in get_config().datasets.items():
            access = dataset_access(request.user, dataset)
            if access is not Access.NONE:
                datasets.append(describe_dataset(slug, dataset, access))
        return Response({"datasets": datasets})


class DatasetDetailView(APIView):
    def get(self, request: Request, dataset: str) -> Response:
        spec, access = get_dataset(request, dataset)
        return Response(describe_dataset(dataset, spec, access))


class RecordListView(APIView):
    """List and filter a dataset's records, or create one."""

    def get(self, request: Request, dataset: str) -> Response:
        spec, access = get_dataset(request, dataset)
        identifiable = access is Access.IDENTIFIABLE
        records = schema.apply_filters(
            Record.objects.filter(dataset=dataset).order_by("id"),
            spec,
            request.query_params,
            identifiable,
            reserved=PAGINATION_PARAMS,
        )
        paginator = StandardPagination()
        page = paginator.paginate_queryset(records, request, view=self) or []
        return paginator.get_paginated_response(
            [schema.present(record, spec, identifiable) for record in page]
        )

    def post(self, request: Request, dataset: str) -> Response:
        spec, access = get_dataset(request, dataset)
        if access is not Access.IDENTIFIABLE:
            raise PermissionDenied
        data = schema.validate_data(spec, request_record_data(request))
        try:
            with transaction.atomic():
                record = Record.objects.create(
                    dataset=dataset, record_id=str(data[spec.record_id_field]), data=data
                )
        except IntegrityError as exc:
            raise ValidationError({"data": "A record with this ID already exists."}) from exc
        return Response(schema.present(record, spec, True), status=status.HTTP_201_CREATED)


class RecordDetailView(APIView):
    """Read, replace, update or delete one record. Only identifiable roles may see by ID."""

    def get_record(self, request: Request, dataset: str, pk: int) -> tuple[DatasetSpec, Record]:
        spec, access = get_dataset(request, dataset)
        if access is not Access.IDENTIFIABLE:
            raise PermissionDenied
        try:
            return spec, Record.objects.get(dataset=dataset, pk=pk)
        except Record.DoesNotExist as exc:
            raise Http404 from exc

    def get(self, request: Request, dataset: str, pk: int) -> Response:
        spec, record = self.get_record(request, dataset, pk)
        return Response(schema.present(record, spec, True))

    def put(self, request: Request, dataset: str, pk: int) -> Response:
        return self._save(request, dataset, pk, partial=False)

    def patch(self, request: Request, dataset: str, pk: int) -> Response:
        return self._save(request, dataset, pk, partial=True)

    def delete(self, request: Request, dataset: str, pk: int) -> Response:
        _, record = self.get_record(request, dataset, pk)
        record.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    def _save(self, request: Request, dataset: str, pk: int, partial: bool) -> Response:
        spec, record = self.get_record(request, dataset, pk)
        incoming = request_record_data(request)
        if partial and isinstance(incoming, dict):
            incoming = {**record.data, **incoming}
        record.data = schema.validate_data(spec, incoming)
        record.record_id = str(record.data[spec.record_id_field])
        try:
            with transaction.atomic():
                record.save()
        except IntegrityError as exc:
            raise ValidationError({"data": "A record with this ID already exists."}) from exc
        return Response(schema.present(record, spec, True))
