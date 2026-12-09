from django.contrib.auth.models import AbstractUser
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
