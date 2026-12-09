"""Pull records from a dataset's sources into the gateway."""

import logging
import os
from typing import Any
from urllib.parse import urlparse

import requests
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from .config import DatasetSpec, SourceSpec
from .models import Record, SyncRun
from .schema import validate_data

logger = logging.getLogger(__name__)


class SourceError(Exception):
    pass


def get_path(item: Any, path: str) -> Any:
    """Follow a dotted path such as "patient.age" into nested objects. Return None if absent."""
    for key in filter(None, path.split(".")):
        if not isinstance(item, dict):
            return None
        item = item.get(key)
    return item


def fetch(source: SourceSpec) -> list[Any]:
    url = str(source.url)
    if settings.SOURCE_URL_REQUIRE_HTTPS and urlparse(url).scheme != "https":
        raise SourceError("The source URL must use https.")
    headers = {"Accept": "application/json"}
    for header, env_var in source.headers_from_env.items():
        value = os.environ.get(env_var)
        if not value:
            raise SourceError(f"Environment variable {env_var} is not set.")
        headers[header] = value
    try:
        # No redirects, so a source cannot bounce the request to an internal address.
        response = requests.get(
            url, headers=headers, timeout=source.timeout_seconds, allow_redirects=False
        )
        response.raise_for_status()
        if response.is_redirect:
            raise SourceError(f"The source redirected with status {response.status_code}.")
        body = response.json()
    except (requests.RequestException, ValueError) as exc:
        raise SourceError(str(exc)) from exc
    records = get_path(body, source.records_path)
    if not isinstance(records, list):
        raise SourceError(f"No list of records at {source.records_path or 'the top level'}.")
    return records


def sync_source(dataset_slug: str, dataset: DatasetSpec, source_slug: str) -> SyncRun:
    """Fetch a source, map each record to the dataset's fields, and upsert the valid ones."""
    source = dataset.sources[source_slug]
    run = SyncRun.objects.create(dataset=dataset_slug, source=source_slug)
    try:
        items = fetch(source)
    except SourceError as exc:
        logger.warning("Sync of %s/%s failed: %s", dataset_slug, source_slug, exc)
        run.status = SyncRun.Status.FAILED
        run.error = str(exc)[:1000]
        run.finished_at = timezone.now()
        run.save()
        return run

    run.fetched = len(items)
    with transaction.atomic():
        for item in items:
            mapped = {name: get_path(item, path) for name, path in source.field_map.items()}
            try:
                data = validate_data(dataset, mapped)
            except ValidationError:
                run.rejected += 1
                continue
            _, created = Record.objects.update_or_create(
                dataset=dataset_slug,
                source=source_slug,
                record_id=str(data[dataset.record_id_field]),
                defaults={"data": data},
            )
            if created:
                run.created += 1
            else:
                run.updated += 1
    if run.rejected:
        logger.warning("Sync of %s/%s rejected %d records", dataset_slug, source_slug, run.rejected)
    run.status = SyncRun.Status.SUCCEEDED
    run.finished_at = timezone.now()
    run.save()
    return run
