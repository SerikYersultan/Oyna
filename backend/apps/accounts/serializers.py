from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from .models import OwnerStatus, Role, User


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ("id", "email", "display_name", "role", "owner_status")


class StrictSerializer(serializers.Serializer):
    def to_internal_value(self, data):
        if isinstance(data, dict):
            unexpected = data.keys() - self.fields.keys()
            if unexpected:
                raise serializers.ValidationError(
                    {field: ["This field is not allowed."] for field in unexpected}
                )
        return super().to_internal_value(data)


class LoginSerializer(StrictSerializer):
    email = serializers.EmailField(max_length=254)
    password = serializers.CharField(trim_whitespace=False, max_length=128, write_only=True)

    def validate_email(self, email):
        return User.objects.normalize_email(email)


class RegistrationSerializer(LoginSerializer):
    display_name = serializers.CharField(max_length=80)
    role = serializers.ChoiceField(choices=[Role.PLAYER, Role.OWNER], default=Role.PLAYER)

    def validate(self, attrs):
        user = User(email=attrs["email"], display_name=attrs["display_name"])
        try:
            validate_password(attrs["password"], user)
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"password": exc.messages}) from exc
        return attrs

    def create(self, validated_data):
        role = validated_data["role"]
        return User.objects.create_user(
            **validated_data,
            owner_status=OwnerStatus.PENDING if role == Role.OWNER else None,
        )
