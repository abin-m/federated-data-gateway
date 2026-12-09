from django.urls import path

from .views import aggregate, auth, datasets, sources

urlpatterns = [
    path("signup/", auth.UserSignupView.as_view(), name="signup"),
    path("login/", auth.UserLoginView.as_view(), name="login"),
    path("logout/", auth.LogoutView.as_view(), name="logout"),
    path("token/refresh/", auth.CustomTokenRefreshView.as_view(), name="token-refresh"),
    path("datasets/", datasets.DatasetListView.as_view(), name="dataset-list"),
    path("datasets/<slug:dataset>/", datasets.DatasetDetailView.as_view(), name="dataset-detail"),
    path(
        "datasets/<slug:dataset>/records/",
        datasets.RecordListView.as_view(),
        name="record-list",
    ),
    path(
        "datasets/<slug:dataset>/records/<int:pk>/",
        datasets.RecordDetailView.as_view(),
        name="record-detail",
    ),
    path(
        "datasets/<slug:dataset>/aggregate/",
        aggregate.AggregateView.as_view(),
        name="aggregate",
    ),
    path(
        "datasets/<slug:dataset>/sources/",
        sources.SourceListView.as_view(),
        name="source-list",
    ),
    path(
        "datasets/<slug:dataset>/sources/<slug:source>/sync/",
        sources.SyncView.as_view(),
        name="source-sync",
    ),
    path("mock-source/", sources.MockSourceView.as_view(), name="mock-source"),
]
