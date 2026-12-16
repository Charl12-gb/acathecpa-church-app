"""
Jetons de connexion liés au mot de passe.

Chaque jeton émis par la connexion, le rafraîchissement ou le changement de mot
de passe porte une empreinte du mot de passe (claim « pwd_fp »). Quand le mot de
passe change (profil ou « Mot de passe oublié »), l'empreinte change : les jetons
des autres appareils sont refusés (401, « session expirée » côté site).

Un jeton SANS empreinte reste accepté : jetons émis avant cette version, et jetons
fabriqués par RefreshToken.for_user(user) (outils et tests). Il n'en reçoit jamais
au rafraîchissement : sinon un jeton volé recevrait l'empreinte du NOUVEAU mot de
passe et survivrait au changement.

Deuxième garde, valable avec ou sans empreinte : User.password_changed_at, rempli à
chaque changement ou réinitialisation du mot de passe (et au premier mot de passe
d'un compte invité). Un jeton émis avant (claim « iat ») est refusé, avec une marge
d'une seconde (« iat » est arrondi à la seconde) pour garder ceux émis au moment même.

Ce module est chargé par REST_FRAMEWORK["DEFAULT_AUTHENTICATION_CLASSES"] : il ne
doit pas importer rest_framework.views (import circulaire).
"""
from __future__ import annotations

from django.utils.crypto import constant_time_compare, salted_hmac
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import AuthenticationFailed
from rest_framework_simplejwt.tokens import RefreshToken

FINGERPRINT_CLAIM = "pwd_fp"
_SALT = "acathecpa.auth_tokens.password_fingerprint"


def password_fingerprint(user) -> str:
    """Change à chaque changement de mot de passe ; ne révèle rien du mot de passe."""
    return salted_hmac(_SALT, user.password or "").hexdigest()[:20]


# « iat » est en secondes entières : un jeton émis dans la même seconde que le
# changement reste valable.
ISSUED_AT_MARGIN_SECONDS = 1


def issued_before_password_change(payload, user) -> bool:
    """Vrai si le jeton a été émis avant le dernier changement du mot de passe."""
    changed_at = getattr(user, "password_changed_at", None)
    if changed_at is None:
        return False
    issued_at = payload.get("iat")
    if not isinstance(issued_at, (int, float)):
        return True  # date d'émission inconnue : on ne peut pas prouver qu'il est récent
    return issued_at + ISSUED_AT_MARGIN_SECONDS < changed_at.timestamp()


def token_matches_password(payload, user) -> bool:
    """
    Vrai si le jeton est toujours valable pour ce mot de passe : émis après le dernier
    changement, et empreinte à jour (ou absente : ancien jeton, RefreshToken.for_user).
    """
    if issued_before_password_change(payload, user):
        return False
    fingerprint = payload.get(FINGERPRINT_CLAIM)
    if fingerprint is None:
        return True
    return constant_time_compare(str(fingerprint), password_fingerprint(user))


def refresh_token_for(user, *, with_fingerprint: bool = True) -> RefreshToken:
    """
    Jeton de rafraîchissement (et, via .access_token, d'accès). Avec empreinte, sauf
    pour remplacer un jeton qui n'en avait pas (rafraîchissement d'un ancien jeton).
    """
    refresh = RefreshToken.for_user(user)
    if with_fingerprint:
        refresh[FINGERPRINT_CLAIM] = password_fingerprint(user)
    return refresh


def has_fingerprint(payload) -> bool:
    return payload.get(FINGERPRINT_CLAIM) is not None


class PasswordBoundJWTAuthentication(JWTAuthentication):
    """JWTAuthentication qui refuse un jeton émis avant un changement de mot de passe."""

    def get_user(self, validated_token):
        user = super().get_user(validated_token)
        if not token_matches_password(validated_token, user):
            raise AuthenticationFailed(
                "Votre mot de passe a été modifié : reconnectez-vous.", code="password_changed"
            )
        return user
