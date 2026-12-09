"""What each user can see, from their role and the gateway config."""

from enum import Enum
from typing import Any

from rest_framework.permissions import BasePermission
from rest_framework.request import Request

from .config import DatasetSpec, get_config


class Access(Enum):
    NONE = "none"
    ANONYMIZED = "anonymized"
    IDENTIFIABLE = "identifiable"


def is_admin(user: Any) -> bool:
    if not user.is_authenticated:
        return False
    return bool(user.is_superuser) or user.role in get_config().admin_roles


def dataset_access(user: Any, dataset: DatasetSpec) -> Access:
    if not user.is_authenticated:
        return Access.NONE
    if is_admin(user) or user.role in dataset.identifiable_roles:
        return Access.IDENTIFIABLE
    if user.role in dataset.anonymized_roles:
        return Access.ANONYMIZED
    return Access.NONE


class IsGatewayAdmin(BasePermission):
    def has_permission(self, request: Request, view: Any) -> bool:
        return is_admin(request.user)
