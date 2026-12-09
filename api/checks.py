from typing import Any

from django.core.checks import CheckMessage, Error, register
from pydantic import ValidationError

from .config import get_config


@register()
def check_gateway_config(**kwargs: Any) -> list[CheckMessage]:
    try:
        get_config()
    except (OSError, ValidationError, ValueError) as exc:
        return [Error(f"The gateway config is invalid: {exc}", id="gateway.E001")]
    return []
