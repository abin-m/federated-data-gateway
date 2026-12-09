from django.contrib import admin
from django.urls import include, path

from federated_gateway.api.views.health import HealthView

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/", include("federated_gateway.api.urls")),
    path("healthz/", HealthView.as_view(), name="healthz"),
]
