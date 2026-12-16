"""Authentication endpoints (register, login, refresh, forgot/reset password, me)."""
from __future__ import annotations

import logging
import re

from django.contrib.auth import password_validation
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from apps.audit.services import record
from config.auth_tokens import has_fingerprint, refresh_token_for, token_matches_password
from apps.permissions.permissions import check_permission

from . import services, throttle
from .hierarchy import can_assign_role, role_name
from .models import User
from .serializers import (
    ChangePasswordSerializer,
    ForgotPasswordSerializer,
    FlexibleLoginSerializer,
    MeUpdateSerializer,
    NotificationPreferencesSerializer,
    RefreshTokenSerializer,
    RegisterSerializer,
    ResetPasswordSerializer,
    UserSerializer,
)

logger = logging.getLogger(__name__)

EMAIL_RE = re.compile(r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$")
PHONE_RE = re.compile(r"^\+?[1-9]\d{1,14}$")

# Audit action written when an administrator creates an account (string kept
# here: the audit app lists its labels, see apps/audit/models.AuditAction).
AUDIT_USER_CREATED = "user.created"


def _wait_text(seconds: int) -> str:
    minutes = max(1, -(-seconds // 60))  # rounded up
    return f"{minutes} minute{'s' if minutes > 1 else ''}"


def token_pair(user: User, *, with_fingerprint: bool = True) -> dict:
    """Response of login and refresh. The tokens carry the password fingerprint:
    changing the password closes the sessions of the other devices. A token
    without fingerprint is never given one when refreshed (config/auth_tokens.py)."""
    refresh = refresh_token_for(user, with_fingerprint=with_fingerprint)
    return {
        "access_token": str(refresh.access_token),
        "refresh_token": str(refresh),
        "token_type": "bearer",
        "user": UserSerializer(user).data,
    }


def password_errors(password: str, user: User | None = None) -> list[str]:
    """Rules of settings.AUTH_PASSWORD_VALIDATORS the password breaks (French
    messages, see config/password_validators.py); empty list: accepted."""
    try:
        password_validation.validate_password(password, user)
    except DjangoValidationError as exc:
        return list(dict.fromkeys(exc.messages))
    return []


def unblock_login(user: User) -> None:
    """A successful password reset lifts the login block of the account."""
    identifiers = [services.login_identifier(user.email)] if user.email else []
    if user.phone:
        identifiers.append(services.login_identifier(user.phone))
    throttle.login_unblock_account(*identifiers)


class RegisterView(APIView):
    """
    Inscription publique (toujours un étudiant). Ancien chemin conservé : un compte
    créé par une personne autorisée à créer des utilisateurs (le back-office passe
    maintenant par POST /users/) ; le rôle peut alors être choisi, et l'invitation
    par email ne part que si aucun mot de passe n'a été saisi.
    """
    permission_classes = [AllowAny]

    def post(self, request):
        by_admin = check_permission(request.user, "create_user")
        requested_role = request.data.get("role_name") or request.data.get("role")
        if requested_role and by_admin and not can_assign_role(request.user, requested_role):
            return Response(
                {"detail": "Seul un super administrateur peut créer un compte super administrateur."},
                status=status.HTTP_403_FORBIDDEN,
            )
        serializer = RegisterSerializer(data=request.data, context={"can_assign_role": by_admin})
        password = request.data.get("password")
        if not serializer.is_valid():
            errors = dict(serializer.errors)
            if password and isinstance(password, str) and "password" not in errors:
                # Le serializer ne vérifie les règles du mot de passe (AUTH_PASSWORD_VALIDATORS)
                # que si les autres champs sont bons : on les ajoute ici pour que la
                # personne voie toutes ses erreurs en une fois.
                candidate = User(
                    email=str(request.data.get("email") or ""),
                    name=str(request.data.get("name") or ""),
                    phone=str(request.data.get("phone") or ""),
                )
                rules = password_errors(password, candidate)
                if rules:
                    errors["password"] = rules
            return Response(errors, status=status.HTTP_400_BAD_REQUEST)
        user = serializer.save()

        if by_admin:
            record(request.user, AUDIT_USER_CREATED, target_type="user", target_id=user.id,
                   target_label=user.email, role=role_name(user))
            # Même règle que les pages Utilisateurs et Professeurs : l'invitation
            # ne part que si l'admin n'a pas fixé de mot de passe.
            services.welcome_account_created_by_admin(
                user, password_given=bool(password), invited_by=request.user
            )
        elif user.email:
            # Welcome email with the confirmation link (login works meanwhile).
            services.send_verification_email(user)

        return Response(UserSerializer(user).data, status=status.HTTP_201_CREATED)


class LoginView(APIView):
    """OAuth2-style login (form data: username + password). Username = email or phone."""
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = FlexibleLoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        username = serializer.validated_data["username"]
        # "+229 90 00 00 00" and "22990000000" count as the same account.
        identifier = services.login_identifier(username)

        wait = throttle.login_retry_after(request, identifier)
        if wait:
            response = Response(
                {
                    "detail": (
                        "Trop de tentatives de connexion. Réessayez dans "
                        f"{_wait_text(wait)} ou utilisez « Mot de passe oublié »."
                    ),
                    "retry_after": wait,
                },
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )
            response["Retry-After"] = str(wait)
            return response
        user = services.authenticate_user_flexible(
            username=username,
            password=serializer.validated_data["password"],
        )
        if not user:
            throttle.login_failed(request, identifier)
            return Response(
                {"detail": "Identifiant (email ou téléphone) ou mot de passe incorrect."},
                status=status.HTTP_401_UNAUTHORIZED,
            )
        throttle.login_succeeded(request, identifier)
        if not user.is_active:
            return Response(
                {"detail": "Ce compte est désactivé. Contactez l'administration pour le réactiver."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(token_pair(user))


class RefreshTokenView(APIView):
    permission_classes = [AllowAny]
    # The refresh token comes in the Authorization header (front convention):
    # the default authentication would read it as an access token and refuse it
    # (401), so every session ended when its access token expired.
    authentication_classes: list = []

    def post(self, request):
        # Accept refresh token from either request body (`refresh_token`) OR
        # `Authorization: Bearer <refresh_token>` header (frontend convention).
        token_value = request.data.get("refresh_token") if hasattr(request, "data") else None
        if not token_value:
            auth_header = request.META.get("HTTP_AUTHORIZATION", "")
            if auth_header.lower().startswith("bearer "):
                token_value = auth_header.split(" ", 1)[1].strip()
        if not token_value:
            return Response(
                {"detail": "Session expirée : reconnectez-vous."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            refresh = RefreshToken(token_value)
            user_id = refresh.payload.get("user_id")
        except (InvalidToken, TokenError):
            return Response(
                {"detail": "Session expirée : reconnectez-vous."},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        user = User.objects.filter(pk=user_id, is_active=True).first()
        if not user:
            return Response(
                {"detail": "Compte introuvable ou désactivé : reconnectez-vous."},
                status=status.HTTP_401_UNAUTHORIZED,
            )
        # Password changed since this session was opened (on this device or
        # another): the session is closed. A token without fingerprint (issued
        # before this rule) is still accepted if it is more recent than the last
        # password change, and its replacement stays without fingerprint.
        if not token_matches_password(refresh.payload, user):
            return Response(
                {"detail": "Votre mot de passe a été modifié : reconnectez-vous.", "code": "password_changed"},
                status=status.HTTP_401_UNAUTHORIZED,
            )
        return Response(token_pair(user, with_fingerprint=has_fingerprint(refresh.payload)))


FORGOT_PASSWORD_MESSAGE = (
    "Si un compte existe avec cette adresse, un lien pour choisir un nouveau mot de passe "
    "vient de lui être envoyé. Pensez à regarder dans les courriers indésirables."
)


class ForgotPasswordView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = ForgotPasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"]

        user = services.get_user_by_email(email)
        if user and user.is_active:
            try:
                services.send_password_reset_email(user)
            except Exception as exc:  # noqa: BLE001
                logger.error("Forgot-password flow failed for %s: %s", email, exc)
        else:
            logger.info("Password reset requested for unknown/inactive: %s", email)

        # Same answer whether the account exists or not.
        return Response({"message": FORGOT_PASSWORD_MESSAGE})


class ResetPasswordView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = ResetPasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        email = services.verify_password_reset_token(serializer.validated_data["token"])
        if not email:
            return Response(
                {"detail": (
                    "Ce lien est invalide, a déjà servi ou a expiré. "
                    "Demandez-en un nouveau avec « Mot de passe oublié »."
                )},
                status=status.HTTP_400_BAD_REQUEST,
            )

        user = services.get_user_by_email(email)
        if not user or not user.is_active:
            return Response(
                {"detail": "Ce compte est introuvable ou désactivé : le mot de passe ne peut pas être changé."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        new_password = serializer.validated_data["new_password"]
        rules = password_errors(new_password, user)
        if rules:
            return Response({"new_password": rules}, status=status.HTTP_400_BAD_REQUEST)

        # Account created by an administrator: no password yet, the person
        # chooses the first one through the invitation link.
        first_password = not user.has_usable_password()
        # set_password also dates the change: every token issued before is refused.
        user.set_password(new_password)
        # Opening a link sent to the inbox also proves the address.
        user.email_verified = True
        user.save(update_fields=["password", "password_changed_at", "email_verified", "updated_at"])
        # Whoever opened the link owns the mailbox: the login block is lifted.
        unblock_login(user)

        # "Your password has been changed" only when there was one before.
        if not first_password:
            try:
                services.send_password_changed_email(user)
            except Exception as exc:  # noqa: BLE001
                logger.error("Password change confirmation email failed for %s: %s", user.email, exc)

        return Response(
            {"message": "Mot de passe enregistré. Vous pouvez maintenant vous connecter."}
        )


class MeView(APIView):
    # Tout compte connecté lit et modifie son propre profil.
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(UserSerializer(request.user).data)

    def patch(self, request):
        serializer = MeUpdateSerializer(request.user, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(UserSerializer(request.user).data)


class ValidateUsernameView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, username: str):
        is_email = bool(EMAIL_RE.match(username))
        is_phone = bool(PHONE_RE.match(username))
        if not (is_email or is_phone):
            return Response(
                {"detail": "Saisissez une adresse email ou un numéro de téléphone valide."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(
            {"username": username, "type": "email" if is_email else "phone", "valid": True}
        )


class ChangePasswordView(APIView):
    """POST /auth/change-password — the logged-in user changes their own password."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = ChangePasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = request.user
        # With a stolen session, the current password must not be guessable:
        # 5 wrong tries per account in 15 minutes, then a pause.
        wait = throttle.password_change_retry_after(user)
        if wait:
            response = Response(
                {"detail": f"Trop d'essais : réessayez dans {_wait_text(wait)}.", "retry_after": wait},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )
            response["Retry-After"] = str(wait)
            return response
        if not user.check_password(serializer.validated_data["current_password"]):
            throttle.password_change_failed(user)
            return Response(
                {"detail": "Le mot de passe actuel est incorrect."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        throttle.password_change_succeeded(user)
        new_password = serializer.validated_data["new_password"]
        rules = password_errors(new_password, user)
        if rules:
            return Response({"new_password": rules}, status=status.HTTP_400_BAD_REQUEST)
        # set_password also dates the change: every token issued before is refused.
        user.set_password(new_password)
        user.save(update_fields=["password", "password_changed_at", "updated_at"])
        services.send_password_changed_email(user, from_profile=True)
        # The other devices are signed out (their tokens carry the old
        # fingerprint); this one receives new tokens and stays signed in.
        pair = token_pair(user)
        return Response({
            "message": "Mot de passe modifié. Vos autres appareils ont été déconnectés.",
            "access_token": pair["access_token"],
            "refresh_token": pair["refresh_token"],
            "token_type": pair["token_type"],
        })


class VerifyEmailView(APIView):
    """POST /auth/verify-email {token} — link from the sign-up email."""

    permission_classes = [AllowAny]
    authentication_classes: list = []

    def post(self, request):
        email = services.verify_email_token(request.data.get("token", ""))
        user = services.get_user_by_email(email) if email else None
        if not user:
            return Response(
                {"detail": "Ce lien de confirmation est invalide ou expiré. Demandez-en un nouveau depuis votre espace."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not user.email_verified:
            user.email_verified = True
            user.save(update_fields=["email_verified", "updated_at"])
        return Response({"message": "Adresse email confirmée."})


class ResendVerificationView(APIView):
    """POST /auth/resend-verification — send the confirmation link again (once a minute at most)."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        if request.user.email_verified:
            return Response({"message": "Votre adresse est déjà confirmée."})
        wait = throttle.resend_verification_retry_after(request.user)
        if wait:
            response = Response(
                {
                    "detail": (
                        "Un lien vient déjà de vous être envoyé. Patientez "
                        f"{wait} seconde{'s' if wait > 1 else ''} avant d'en demander un nouveau."
                    ),
                    "retry_after": wait,
                },
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )
            response["Retry-After"] = str(wait)
            return response
        services.send_verification_email(request.user)
        return Response({"message": f"Un nouveau lien a été envoyé à {request.user.email}."})


class NotificationPreferencesView(APIView):
    """GET / PATCH /auth/notification-preferences — email preferences of the logged-in user."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(NotificationPreferencesSerializer(request.user).data)

    def patch(self, request):
        serializer = NotificationPreferencesSerializer(request.user, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)
