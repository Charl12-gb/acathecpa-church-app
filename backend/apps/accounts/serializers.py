from __future__ import annotations

from datetime import date
from typing import Optional

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied
from rest_framework_simplejwt.tokens import RefreshToken

from apps.permissions.models import Role, UserRoleEnum
from apps.permissions.serializers import RoleSerializer
from apps.team.validators import clean_photo_url

from .models import ProfessorProfile, User
from .hierarchy import can_assign_role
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


def clean_password(password, user=None):
    """
    Règles de mot de passe configurées (AUTH_PASSWORD_VALIDATORS : longueur,
    ressemblance avec le nom ou l'email, mots de passe courants, chiffres seuls).
    `user` peut être un compte pas encore enregistré (création).
    """
    try:
        validate_password(password, user=user)
    except DjangoValidationError as exc:
        raise serializers.ValidationError(list(exc.messages))
    return password


def clean_avatar(serializer, value):
    """Photo du compte : une image envoyée sur la plateforme, ou vide pour la retirer."""
    instance = getattr(serializer, "instance", None)
    if instance is not None and value == instance.avatar_url:
        return value  # inchangée : déjà acceptée
    return clean_photo_url(value)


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
        fields = ("id", "name", "avatar_url", "professor_profile")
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
            "id", "email", "name", "phone", "country", "birthdate", "avatar_url",
            "role", "is_active", "is_visible", "email_verified", "created_at", "updated_at",
            "professor_profile",
        )
        read_only_fields = fields


class MeUpdateSerializer(serializers.ModelSerializer):
    """Self-service profile update (limited, safe fields only)."""

    class Meta:
        model = User
        fields = ("name", "phone", "country", "birthdate", "is_visible", "avatar_url")
        extra_kwargs = {
            **{f: {"required": False} for f in fields},
            "phone": {"required": False, "validators": []},
        }

    def validate_name(self, value):
        return clean_name(value)

    def validate_phone(self, value):
        return clean_phone(value, exclude_pk=self.instance.pk if self.instance else None)

    def validate_avatar_url(self, value):
        return clean_avatar(self, value)

    def validate_birthdate(self, value):
        return clean_birthdate(value)


ROLE_UNKNOWN = "Rôle inconnu."
ROLE_CONFLICT = "Deux rôles différents ont été envoyés : choisissez-en un seul."


def _role_by_id(role_id) -> Optional[Role]:
    try:
        return Role.objects.filter(pk=role_id).first()
    except (DjangoValidationError, ValueError, TypeError):
        return None  # identifiant mal formé


def resolve_requested_role(*, role_name=None, role_id=None, other_name=None) -> Optional[Role]:
    """
    Le rôle demandé, qu'il soit envoyé par son nom, par son identifiant, ou les
    deux : None si aucun, erreur s'ils désignent deux rôles différents ou un
    rôle inconnu. Un seul rôle peut ressortir : celui qui sera enregistré.
    """
    if isinstance(role_name, dict):
        role_name = role_name.get("name")
    if isinstance(other_name, dict):
        other_name = other_name.get("name")
    found = []
    for field, name in (("role", role_name), ("role", other_name)):
        if name in (None, ""):
            continue
        role = Role.objects.filter(name=str(name)).first()
        if role is None:
            raise serializers.ValidationError({field: [ROLE_UNKNOWN]})
        found.append(role)
    if role_id not in (None, ""):
        role = _role_by_id(role_id)
        if role is None:
            raise serializers.ValidationError({"role_id": [ROLE_UNKNOWN]})
        found.append(role)
    if len({role.pk for role in found}) > 1:
        raise serializers.ValidationError({"role": [ROLE_CONFLICT]})
    return found[0] if found else None


class RegisterSerializer(serializers.ModelSerializer):
    """
    Public sign-up (always a student) or account created by an administrator
    (context `can_assign_role`): then the role may be chosen and the password
    may be left out — the person receives an invitation link to choose it.
    """
    # Création par un admin : vide = invitation par email pour choisir son mot de passe.
    password = serializers.CharField(write_only=True, min_length=8, required=False, allow_blank=True)
    role_name = serializers.CharField(write_only=True, required=False)
    role = serializers.CharField(write_only=True, required=False)

    class Meta:
        model = User
        fields = ("email", "name", "phone", "country", "birthdate", "avatar_url", "password", "role_name", "role")
        extra_kwargs = {
            "email": {"validators": []},
            "phone": {"validators": []},
            "country": {"required": False, "allow_null": True, "allow_blank": True},
            "birthdate": {"required": False, "allow_null": True, "allow_blank": True},
            "avatar_url": {"required": False, "allow_null": True, "allow_blank": True},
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
            # Inscription publique : pas de photo (on l'ajoute ensuite depuis son profil).
            fields.pop("avatar_url", None)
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

    def validate_avatar_url(self, value):
        return clean_photo_url(value)

    def validate(self, attrs):
        role_name, other_name = attrs.pop("role_name", None), attrs.pop("role", None)
        new_role = None
        if self._by_admin:
            # Un seul rôle, celui qui sera enregistré ; « role_name » et « role »
            # ne peuvent pas désigner deux rôles différents.
            new_role = resolve_requested_role(role_name=role_name, other_name=other_name)
            actor = self.context.get("actor")
            if new_role is not None and actor is not None:
                if not can_assign_role(actor, new_role.name):
                    raise PermissionDenied("Seul un super administrateur peut créer un compte super administrateur.")
        # Inscription publique : toujours étudiant, quoi qu'on envoie.
        attrs["new_role"] = new_role
        password = attrs.get("password")
        if password:
            # Compte pas encore enregistré : sert à la règle « trop proche du nom ou de l'email ».
            candidate = User(email=attrs.get("email") or "", name=attrs.get("name") or "")
            try:
                clean_password(password, user=candidate)
            except serializers.ValidationError as exc:
                raise serializers.ValidationError({"password": exc.detail})
        return attrs

    def create(self, validated_data: dict) -> User:
        password = validated_data.pop("password", None)
        new_role = validated_data.pop("new_role", None)
        validated_data.pop("role_name", None)
        validated_data.pop("role", None)
        # Public sign-up always yields a student. Only a caller allowed to
        # create users (admin back-office) may pick another role (see validate).
        role = new_role if (new_role is not None and self._by_admin) else \
            Role.objects.filter(name=UserRoleEnum.STUDENT).first()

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
            "email", "name", "phone", "country", "birthdate", "avatar_url",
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
        if value in (None, ""):
            return None
        if _role_by_id(value) is None:
            raise serializers.ValidationError(ROLE_UNKNOWN)
        return value

    def validate_avatar_url(self, value):
        return clean_avatar(self, value)

    def validate(self, attrs):
        # Le rôle réellement enregistré, que le formulaire l'envoie par son nom
        # (« role ») ou par son identifiant (« role_id ») : c'est sur CE rôle que
        # la vue vérifie qui a le droit de l'attribuer (voir requested_role).
        attrs["new_role"] = resolve_requested_role(
            role_name=attrs.pop("role", None), role_id=attrs.pop("role_id", None))
        password = attrs.get("password")
        if password:
            # Ressemblance comparée au nom et à l'email tels qu'ils seront enregistrés.
            candidate = User(
                email=attrs.get("email", self.instance.email),
                name=attrs.get("name", self.instance.name),
            )
            try:
                clean_password(password, user=candidate)
            except serializers.ValidationError as exc:
                raise serializers.ValidationError({"password": exc.detail})
        return attrs

    @property
    def requested_role(self) -> Optional[Role]:
        """Rôle demandé (après is_valid), ou None si le rôle ne change pas."""
        return self.validated_data.get("new_role")

    def update(self, instance: User, validated_data: dict) -> User:
        password = validated_data.pop("password", None)
        new_role = validated_data.pop("new_role", None)
        if new_role is not None:
            instance.role = new_role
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
