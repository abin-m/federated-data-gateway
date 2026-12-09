"""Signup, login, token refresh and logout."""

from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.views import (
    TokenBlacklistView,
    TokenObtainPairView,
    TokenRefreshView,
)

from ..serializers import UserSignupSerializer


class UserSignupView(APIView):
    permission_classes = [AllowAny]
    throttle_scope = "auth"

    def post(self, request: Request) -> Response:
        serializer = UserSignupSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response({"message": "User created."}, status=status.HTTP_201_CREATED)


class UserLoginView(TokenObtainPairView):
    throttle_scope = "auth"


class CustomTokenRefreshView(TokenRefreshView):
    throttle_scope = "auth"


class LogoutView(TokenBlacklistView):
    throttle_scope = "auth"
