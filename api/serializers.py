from typing import Any

from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers

from .config import get_config
from .models import CustomUser


class UserSignupSerializer(serializers.ModelSerializer[CustomUser]):
    password = serializers.CharField(write_only=True, style={"input_type": "password"})
    role = serializers.CharField()

    class Meta:
        model = CustomUser
        fields = ["id", "email", "password", "role"]

    def validate_role(self, value: str) -> str:
        if value not in get_config().signup_roles:
            raise serializers.ValidationError(f"{value!r} is not a role you can sign up for.")
        return value

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        validate_password(attrs["password"], CustomUser(email=attrs["email"]))
        return attrs

    def create(self, validated_data: dict[str, Any]) -> CustomUser:
        return CustomUser.objects.create_user(
            username=validated_data["email"],
            email=validated_data["email"],
            password=validated_data["password"],
            role=validated_data["role"],
        )
