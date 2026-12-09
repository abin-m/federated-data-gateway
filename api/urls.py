from django.urls import path

from .views import auth

urlpatterns = [
    path("signup/", auth.UserSignupView.as_view(), name="signup"),
    path("login/", auth.UserLoginView.as_view(), name="login"),
    path("logout/", auth.LogoutView.as_view(), name="logout"),
    path("token/refresh/", auth.CustomTokenRefreshView.as_view(), name="token-refresh"),
]
