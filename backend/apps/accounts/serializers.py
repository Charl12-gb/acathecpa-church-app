from __future__ import annotations

from datetime import date

from rest_framework import serializers
from rest_framework_simplejwt.tokens import RefreshToken

from apps.permissions.models import Role, UserRoleEnum
from apps.permissions.serializers import RoleSerializer

from .models import ProfessorProfile, User
from .services import normalize_phone

EMAIL_TAKEN = "Un compte existe déjà avec cette adresse email."
PHONE_TAKEN = "Un compte existe déjà avec ce numéro de téléphone."
PASSWORD_REQUIRED = "Choisissez un mot de passe d'au moins 8 caractères."
COUNTRY_REQUIRED = "Indiquez votre pays."


def clean_phone(value, exclude_pk=None):
    """Validate + normalise a phone number ("" -> None) and check it is not taken."""
    try:
        phone = normalize_phone(value)
    except ValueError as exc:
        raise serializers.ValidationError(str(exc))
    if phone and User.objects.filter(phone=phone).exclude(pk=exclude_pk).exists():
        raise serializers.ValidationError(PHONE_TAKEN)
    # Phone is unique: store "no phone" as NULL, never as "".
    return phone


NAME_FORBIDDEN_CHARS = "Le nom ne peut pas contenir les caractères < ou >."


def clean_name(value):
    """No HTML in names (shown on certificates, alumni directory, emails…)."""
    if value and ("<" in value or ">" in value):
        raise serializers.ValidationError(NAME_FORBIDDEN_CHARS)
    return value.strip() if isinstance(value, str) else value


def clean_birthdate(value):
    """Optional; when given: a real date (YYYY-MM-DD) in the past."""
    if not value:
        return None
    try:
        born = date.fromisoformat(str(value)[:10])
    except ValueError:
        raise serializers.ValidationError("Date de naissance invalide (format attendu : AAAA-MM-JJ).")
    if born >= date.today() or born.year < 1900:
        raise serializers.ValidationError("Date de naissance invalide.")
    return born.isoformat()


# --------------------------------------------------------------------------- #
# Professor profile
# --------------------------------------------------------------------------- #
class ProfessorProfileSerializer(serializers.ModelSerializer):
    user_id = serializers.IntegerField(read_only=True)

    class Meta:
        model = ProfessorProfile
        fields = (
            "id", "user_id",
            "specialization", "bio", "education", "experience", "skills", "social_links",
            "created_at", "updated_at",
        )
        read_only_fields = ("id", "user_id", "created_at", "updated_at")


class PublicUserSerializer(serializers.ModelSerializer):
    """What visitors may see of an author or instructor (no email, phone, birthdate)."""
    professor_profile = ProfessorProfileSerializer(read_only=True)

    class Meta:
        model = User
        fields = ("id", "name", "professor_profile")
        read_only_fields = fields


# --------------------------------------------------------------------------- #
# User read / write
# --------------------------------------------------------------------------- #
class UserSerializer(serializers.ModelSerializer):
    """Read serializer (mirrors FastAPI `User` schema)."""
    role = RoleSerializer(read_only=True)
    professor_profile = ProfessorProfileSerializer(read_only=True)

    class Meta:
        model = User
        fields = (
            "id", "email", "name", "phone", "country", "birthdate",
            "role", "is_active", "is_visible", "email_verified", "created_at", "updated_at",
            "professor_profile",
        )
        read_only_fields = fields


class MeUpdateSerializer(serializers.ModelSerializer):
    """Self-service profile update (limited, safe fields only)."""

    class Meta:
        model = User
        fields = ("name", "phone", "country", "birthdate", "is_visible")
        extra_kwargs = {
            **{f: {"required": False} for f in fields},
            "phone": {"required": False, "validators": []},
        }

    def validate_name(self, value):
        return clean_name(value)

    def validate_phone(self, value):
        return clean_phone(value, exclude_pk=self.instance.pk if self.instance else None)

    def validate_birthdate(self, value):
        return clean_birthdate(value)


class RegisterSerializer(serializers.ModelSerializer):
    """
    Public sign-up (always a student) or account created by an administrator
    (context `can_assign_role`): then the role may be chosen and the password
    may be left out — the person receives an invitation link to choose it.
    """
    password = serializers.CharField(write_only=True, min_length=8, required=False)
    role_name = serializers.CharField(write_only=True, required=False)
    role = serializers.CharField(write_only=True, required=False)

    class Meta:
        model = User
        fields = ("email", "name", "phone", "country", "birthdate", "password", "role_name", "role")
        extra_kwargs = {
            "email": {"validators": []},
            "phone": {"validators": []},
            "country": {"required": False, "allow_null": True, "allow_blank": True},
            "birthdate": {"required": False, "allow_null": True, "allow_blank": True},
        }

    @property
    def _by_admin(self) -> bool:
        return bool(self.context.get("can_assign_role"))

    def validate_email(self, value: str) -> str:
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError(EMAIL_TAKEN)
        return value

    def validate_name(self, value):
        return clean_name(value)

    def validate_phone(self, value):
        return clean_phone(value)

    def validate_birthdate(self, value):
        return clean_birthdate(value)

    def get_fields(self):
        fields = super().get_fields()
        if not self._by_admin:
            # Public sign-up: the person types their own password and country.
            fields["password"] = serializers.CharField(
                write_only=True, min_length=8,
                error_messages={"required": PASSWORD_REQUIRED, "blank": PASSWORD_REQUIRED},
            )
            fields["country"] = serializers.CharField(
                max_length=128,
                error_messages={"required": COUNTRY_REQUIRED, "blank": COUNTRY_REQUIRED, "null": COUNTRY_REQUIRED},
            )
        return fields

    def validate_country(self, value):
        return (value or "").strip() or None

    def create(self, validated_data: dict) -> User:
        password = validated_data.pop("password", None)
        requested_role = validated_data.pop("role_name", None) or validated_data.pop("role", None)
        validated_data.pop("role", None)
        # Public sign-up always yields a student. Only a caller allowed to
        # create users (admin back-office) may pick another role.
        role_name = UserRoleEnum.STUDENT
        if requested_role and self._by_admin:
            role_name = requested_role
        role = Role.objects.filter(name=role_name).first()

        user = User(role=role, **validated_data)
        if password:
            user.set_password(password)
        else:
            # Created by an administrator: the invitation link sets the password.
            user.set_unusable_password()
        user.save()
        return user


class UserUpdateSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, required=False, min_length=8)
    role_id = serializers.CharField(write_only=True, required=False, allow_null=True)
    role = serializers.CharField(write_only=True, required=False, allow_null=True)

    class Meta:
        model = User
        fields = (
            "email", "name", "phone", "country", "birthdate",
            "is_active", "password", "role_id", "role",
        )
        extra_kwargs = {
            **{f: {"required": False} for f in fields},
            "email": {"required": False, "validators": []},
            "phone": {"required": False, "validators": []},
        }

    def to_internal_value(self, data):
        # The admin form used to send role as {"name": "..."}; accept both shapes.
        if isinstance(data.get("role"), dict):
            data = {**data, "role": data["role"].get("name")}
        return super().to_internal_value(data)

    def validate_email(self, value: str) -> str:
        if User.objects.filter(email__iexact=value).exclude(pk=self.instance.pk).exists():
            raise serializers.ValidationError(EMAIL_TAKEN)
        return value

    def validate_name(self, value):
        return clean_name(value)

    def validate_phone(self, value):
        return clean_phone(value, exclude_pk=self.instance.pk)

    def validate_birthdate(self, value):
        return clean_birthdate(value)

    def validate_role_id(self, value):
        if value and not Role.objects.filter(pk=value).exists():
            raise serializers.ValidationError("Rôle inconnu.")
        return value

    def update(self, instance: User, validated_data: dict) -> User:
        password = validated_data.pop("password", None)
        role_id = validated_data.pop("role_id", serializers.empty)
        role_name = validated_data.pop("role", serializers.empty)
        if role_id is not serializers.empty:
            instance.role_id = role_id
        elif role_name is not serializers.empty and role_name:
            role_obj = Role.objects.filter(name=role_name).first()
            if role_obj is not None:
                instance.role = role_obj
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        if password:
            instance.set_password(password)
        instance.save()
        return instance


# --------------------------------------------------------------------------- #
# Auth: login, refresh, password reset
# --------------------------------------------------------------------------- #
class FlexibleLoginSerializer(serializers.Serializer):
    username = serializers.CharField()  # email or phone
    password = serializers.CharField(write_only=True)


class TokenPairSerializer(serializers.Serializer):
    """Response payload for /auth/login and /auth/token/refresh."""
    access_token = serializers.CharField()
    refresh_token = serializers.CharField()
    token_type = serializers.CharField(default="bearer")
    user = UserSerializer()

    @staticmethod
    def for_user(user: User) -> dict:
        refresh = RefreshToken.for_user(user)
        return {
            "access_token": str(refresh.access_token),
            "refresh_token": str(refresh),
            "token_type": "bearer",
            "user": UserSerializer(user).data,
        }


class RefreshTokenSerializer(serializers.Serializer):
    refresh_token = serializers.CharField()


class ForgotPasswordSerializer(serializers.Serializer):
    email = serializers.EmailField()


class ChangePasswordSerializer(serializers.Serializer):
    current_password = serializers.CharField()
    new_password = serializers.CharField(min_length=8)


class ResetPasswordSerializer(serializers.Serializer):
    token = serializers.CharField()
    new_password = serializers.CharField(min_length=8)


class NotificationPreferencesSerializer(serializers.ModelSerializer):
    """Email preferences of the logged-in user (profile > Notifications)."""

    class Meta:
        model = User
        fields = ("notify_live_sessions", "notify_newsletter")
