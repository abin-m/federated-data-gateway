from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from federated_gateway.api.config import get_config
from federated_gateway.api.ingest import sync_source
from federated_gateway.api.models import SyncRun


class Command(BaseCommand):
    help = "Pull records from every source, or from the datasets named."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("datasets", nargs="*", help="Dataset slugs. Default: all.")

    def handle(self, *args: Any, **options: Any) -> None:
        config = get_config()
        slugs = options["datasets"] or list(config.datasets)
        unknown = [slug for slug in slugs if slug not in config.datasets]
        if unknown:
            raise CommandError(f"Unknown datasets: {', '.join(unknown)}")
        failed = 0
        for slug in slugs:
            dataset = config.datasets[slug]
            for source_slug in dataset.sources:
                run = sync_source(slug, dataset, source_slug)
                self.stdout.write(
                    f"{slug}/{source_slug}: {run.status}, {run.created} created, "
                    f"{run.updated} updated, {run.rejected} rejected"
                )
                failed += run.status == SyncRun.Status.FAILED
        if failed:
            raise CommandError(f"{failed} sources failed to sync.")
