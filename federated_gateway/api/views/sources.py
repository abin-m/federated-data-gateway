"""Sources, syncs, and a mock source for demos."""

from typing import Any

from django.conf import settings
from django.http import Http404
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from ..access import IsGatewayAdmin
from ..ingest import sync_source
from ..models import SyncRun
from .datasets import get_dataset


def describe_run(run: SyncRun | None) -> dict[str, Any] | None:
    if run is None:
        return None
    return {
        "status": run.status,
        "started_at": run.started_at,
        "finished_at": run.finished_at,
        "fetched": run.fetched,
        "created": run.created,
        "updated": run.updated,
        "rejected": run.rejected,
        "error": run.error,
    }


class SourceListView(APIView):
    """List a dataset's sources with their last sync."""

    permission_classes = [IsGatewayAdmin]

    def get(self, request: Request, dataset: str) -> Response:
        spec, _ = get_dataset(request, dataset)
        sources = []
        for slug, source in spec.sources.items():
            last = SyncRun.objects.filter(dataset=dataset, source=slug).order_by("-id").first()
            sources.append(
                {
                    "slug": slug,
                    "name": source.name,
                    "url": str(source.url),
                    "last_sync": describe_run(last),
                }
            )
        return Response({"sources": sources})


class SyncView(APIView):
    """Pull records from one source now."""

    permission_classes = [IsGatewayAdmin]

    def post(self, request: Request, dataset: str, source: str) -> Response:
        spec, _ = get_dataset(request, dataset)
        if source not in spec.sources:
            raise Http404
        run = sync_source(dataset, spec, source)
        code = (
            status.HTTP_200_OK
            if run.status == SyncRun.Status.SUCCEEDED
            else status.HTTP_502_BAD_GATEWAY
        )
        return Response(describe_run(run), status=code)


class MockSourceView(APIView):
    """Serve sample hospital records for local demos. Off unless ENABLE_MOCK_SOURCE is set."""

    permission_classes = [AllowAny]

    def get(self, request: Request) -> Response:
        if not settings.ENABLE_MOCK_SOURCE:
            raise Http404
        return Response(
            {
                "hospital": "Example Hospital",
                "records": [
                    {
                        "patientId": "P1",
                        "fullName": "Alice Example",
                        "age": "45",
                        "sex": "female",
                        "condition": "Flu",
                        "admitted": "2024-03-01T09:30:00",
                    },
                    {
                        "patientId": "P2",
                        "fullName": "Bob Example",
                        "age": 34,
                        "sex": "male",
                        "condition": "Cough",
                        "admitted": "2024-04-12",
                    },
                    {
                        "patientId": "P3",
                        "fullName": "Carol Example",
                        "age": "unknown",
                        "sex": "female",
                        "condition": "Flu",
                        "admitted": "2024-05-20",
                    },
                ],
            }
        )
