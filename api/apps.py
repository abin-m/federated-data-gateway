from typing import Any

from django.apps import AppConfig
from django.core.signals import setting_changed


def _reload_config(setting: str, **kwargs: Any) -> None:
    if setting == "GATEWAY_CONFIG_PATH":
        from .config import get_config

        get_config.cache_clear()


class ApiConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "api"

    def ready(self) -> None:
        from . import checks  # noqa: F401  registers the config check

        setting_changed.connect(_reload_config)
