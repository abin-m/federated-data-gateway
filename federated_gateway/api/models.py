from django.contrib.auth.models import AbstractUser
from django.contrib.postgres.indexes import GinIndex
from django.core.exceptions import ValidationError
from django.db import models


class CustomUser(AbstractUser):
    # Valid roles come from the gateway config, so the field has no fixed choices.
    role = models.CharField(max_length=50)
    email = models.EmailField(unique=True)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["username", "role"]

    def clean(self) -> None:
        super().clean()
        from .config import get_config

        if self.role not in get_config().roles:
            raise ValidationError({"role": f"Unknown role {self.role!r}."})


class Record(models.Model):
    """One record in a dataset, with its data validated against the dataset's fields."""

    # The unique constraint below indexes dataset and source, so they need no index of their own.
    dataset = models.SlugField(max_length=100, db_index=False)
    # Empty for records created through the API rather than synced from a source.
    source = models.SlugField(max_length=100, blank=True, db_index=False)
    record_id = models.CharField(max_length=255)
    data = models.JSONField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["dataset", "source", "record_id"], name="unique_record_per_source"
            )
        ]
        # Serves the JSON containment test that exact-match filters run on data.
        indexes = [GinIndex(fields=["data"], name="record_data_gin", opclasses=["jsonb_path_ops"])]

    def __str__(self) -> str:
        return f"{self.dataset}/{self.source or '-'}/{self.record_id}"


class SyncRun(models.Model):
    """One pull of records from a source."""

    class Status(models.TextChoices):
        RUNNING = "running", "Running"
        SUCCEEDED = "succeeded", "Succeeded"
        FAILED = "failed", "Failed"

    dataset = models.SlugField(max_length=100, db_index=False)
    source = models.SlugField(max_length=100, db_index=False)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.RUNNING)
    started_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    fetched = models.PositiveIntegerField(default=0)
    created = models.PositiveIntegerField(default=0)
    updated = models.PositiveIntegerField(default=0)
    rejected = models.PositiveIntegerField(default=0)
    error = models.TextField(blank=True)

    class Meta:
        indexes = [models.Index(fields=["dataset", "source", "-started_at"])]

    def __str__(self) -> str:
        return f"{self.dataset}/{self.source} {self.status} at {self.started_at}"
