"""
Django settings for the ACATHECPA project (DRF migration from FastAPI).
"""
import os
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def env(name: str, default: str = "") -> str:
    """Environment variable; an empty value counts as unset (the default applies).

    The deployment script adds each new variable to the production .env with an
    empty value, to be filled in later: until then the application keeps working
    with the default.
    """
    value = os.getenv(name)
    return default if value is None or not value.strip() else value


def env_bool(name: str, default: bool = False) -> bool:
    return env(name, str(default)).lower() in {"1", "true", "yes", "on"}


def env_list(name: str, default: str = "") -> list[str]:
    raw = env(name, default)
    return [item.strip() for item in raw.split(",") if item.strip()]


# --------------------------------------------------------------------------- #
# Core
# --------------------------------------------------------------------------- #
# These two stay strict on purpose: an empty DJANGO_SECRET_KEY is refused by
# Django instead of silently becoming the development key, and an empty
# DJANGO_DEBUG means False, never debug mode by accident.
SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "insecure-dev-secret-change-me")
DEBUG = os.getenv("DJANGO_DEBUG", "True").lower() in {"1", "true", "yes", "on"}
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")

PROJECT_NAME = env("PROJECT_NAME", "ACATHECPA")
PROJECT_VERSION = env("PROJECT_VERSION", "1.0.0")
FRONTEND_URL = env("FRONTEND_URL", "http://localhost:5173")

API_V1_PREFIX = "api/v1"


# --------------------------------------------------------------------------- #
# Applications
# --------------------------------------------------------------------------- #
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",

    # Third-party
    "rest_framework",
    "rest_framework_simplejwt",
    "corsheaders",
    "django_filters",
    "drf_spectacular",

    # Local apps
    "apps.permissions",
    "apps.accounts",
    "apps.courses",
    "apps.enrollments",
    "apps.content",
    "apps.payments",
    "apps.live_sessions",
    "apps.student_dashboard",
    "apps.professors",
    "apps.team",
    "apps.audit",
    "apps.documentation",
    "apps.ai_assist",
]

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"


# --------------------------------------------------------------------------- #
# Database (MySQL via PyMySQL — see config/__init__.py)
# --------------------------------------------------------------------------- #
DATABASES = {
    "default": {
        # Custom wrapper around `django.db.backends.mysql` that skips the
        # MariaDB >= 10.5 version check (XAMPP ships 10.4.x).
        "ENGINE": "config.db_backends.mysql_no_version_check",
        "NAME": env("DB_NAME", "acathecpa"),
        "USER": env("DB_USER", "root"),
        "PASSWORD": env("DB_PASSWORD", ""),
        "HOST": env("DB_HOST", "127.0.0.1"),
        "PORT": env("DB_PORT", "3306"),
        "OPTIONS": {
            "charset": "utf8mb4",
            "init_command": "SET sql_mode='STRICT_TRANS_TABLES'",
        },
    }
}


# --------------------------------------------------------------------------- #
# Auth
# --------------------------------------------------------------------------- #
AUTH_USER_MODEL = "accounts.User"

# Règles de Django avec des messages français (config/password_validators.py).
# Appliquées à l'inscription, au changement et à la réinitialisation du mot de
# passe et au premier mot de passe d'un compte invité (apps/accounts/views_auth.py).
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "config.password_validators.UserAttributeSimilarityValidator",
     "OPTIONS": {"user_attributes": ("email", "name", "phone")}},
    {"NAME": "config.password_validators.MinimumLengthValidator",
     "OPTIONS": {"min_length": 8}},
    {"NAME": "config.password_validators.CommonPasswordValidator"},
    {"NAME": "config.password_validators.NumericPasswordValidator"},
]


# --------------------------------------------------------------------------- #
# REST Framework
# --------------------------------------------------------------------------- #
REST_FRAMEWORK = {
    # Jetons liés au mot de passe : un changement de mot de passe ferme les
    # sessions des autres appareils (voir config/auth_tokens.py).
    "DEFAULT_AUTHENTICATION_CLASSES": (
        "config.auth_tokens.PasswordBoundJWTAuthentication",
    ),
    "DEFAULT_PERMISSION_CLASSES": (
        "rest_framework.permissions.IsAuthenticated",
    ),
    "DEFAULT_FILTER_BACKENDS": (
        "django_filters.rest_framework.DjangoFilterBackend",
        "rest_framework.filters.SearchFilter",
        "rest_framework.filters.OrderingFilter",
    ),
    "DEFAULT_PAGINATION_CLASS": None,
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    # Messages d'erreur en français (« introuvable », session expirée).
    "EXCEPTION_HANDLER": "config.exceptions.api_exception_handler",
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(
        minutes=int(env("ACCESS_TOKEN_LIFETIME_MINUTES", "30"))
    ),
    "REFRESH_TOKEN_LIFETIME": timedelta(
        days=int(env("REFRESH_TOKEN_LIFETIME_DAYS", "7"))
    ),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": False,
    "ALGORITHM": "HS256",
    "SIGNING_KEY": SECRET_KEY,
    "AUTH_HEADER_TYPES": ("Bearer",),
    "USER_ID_FIELD": "id",
    "USER_ID_CLAIM": "user_id",
    "TOKEN_TYPE_CLAIM": "token_type",
}

SPECTACULAR_SETTINGS = {
    "TITLE": PROJECT_NAME,
    "VERSION": PROJECT_VERSION,
    "SERVE_INCLUDE_SCHEMA": False,
}


# --------------------------------------------------------------------------- #
# CORS
# --------------------------------------------------------------------------- #
CORS_ALLOWED_ORIGINS = env_list(
    "CORS_ALLOWED_ORIGINS",
    "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000,http://127.0.0.1:3000",
)
CORS_ALLOW_CREDENTIALS = True

# Origines CSRF de confiance (Django requiert le schéma complet : https://...)
CSRF_TRUSTED_ORIGINS = env_list("CSRF_TRUSTED_ORIGINS", "")


# --------------------------------------------------------------------------- #
# Email
# --------------------------------------------------------------------------- #
EMAIL_ENABLED = env_bool("EMAIL_ENABLED", True)
EMAIL_BACKEND = (
    "django.core.mail.backends.smtp.EmailBackend"
    if EMAIL_ENABLED
    else "django.core.mail.backends.console.EmailBackend"
)
EMAIL_HOST = env("EMAIL_HOST", "")
EMAIL_PORT = int(env("EMAIL_PORT", "587"))
EMAIL_HOST_USER = env("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", True)
EMAIL_USE_SSL = env_bool("EMAIL_USE_SSL", False)
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", "no-reply@acathecpa.local")
EMAIL_FROM_NAME = env("EMAIL_FROM_NAME", PROJECT_NAME)
CONTACT_EMAIL = env("CONTACT_EMAIL", DEFAULT_FROM_EMAIL)


# --------------------------------------------------------------------------- #
# Password reset token
# --------------------------------------------------------------------------- #
PASSWORD_RESET_TOKEN_LIFETIME_MINUTES = int(
    env("PASSWORD_RESET_TOKEN_LIFETIME_MINUTES", "15")
)


# --------------------------------------------------------------------------- #
# Jitsi / JaaS (live sessions)
# --------------------------------------------------------------------------- #
JITSI_APP_ID = env("JITSI_APP_ID", "")
JITSI_JWT = env("JITSI_JWT", "")
JITSI_DOMAIN = env("JITSI_DOMAIN", "8x8.vc")
# Per-user tokens (recommended): API key id "vpaas-magic-cookie-…/xxxxxx" and its
# RSA private key (PEM text with \n, or a path to the .pk file).
JITSI_KID = env("JITSI_KID", "")
JITSI_PRIVATE_KEY = env("JITSI_PRIVATE_KEY", "")


# --------------------------------------------------------------------------- #
# Payments
# --------------------------------------------------------------------------- #
# "feexpay" (default): Mobile Money / card through FeexPay; a payment is only
#   marked as paid after the server has checked it with FeexPay's API.
# "simulation": the student confirms the payment himself (no money moves). Only
#   possible in development (DJANGO_DEBUG=True): refused in production.
PAYMENT_PROVIDER = env("PAYMENT_PROVIDER", "feexpay").strip().lower()
PAYMENT_SIMULATION_ALLOWED = DEBUG and PAYMENT_PROVIDER == "simulation"

# FeexPay (https://docs.feexpay.me). Sandbox: https://sandbox-api.feexpay.me with
# a "test_key_…" key from https://sandbox-app.feexpay.me ; production:
# https://api-v2.feexpay.me with the "fp_…" key, after KYC.
FEEXPAY_BASE_URL = env("FEEXPAY_BASE_URL", "https://sandbox-api.feexpay.me").rstrip("/")
FEEXPAY_API_KEY = env("FEEXPAY_API_KEY", "")
FEEXPAY_SHOP_ID = env("FEEXPAY_SHOP_ID", "")
# Webhook (menu "Webhook" of the FeexPay dashboard → <API>/api/v1/payments/webhook/feexpay).
# HMAC secret "fxp_whsec_…" or, failing that, the Bearer value configured there.
# Even without them a webhook cannot mark a payment as paid: the server always
# re-checks the transaction with FeexPay's API.
FEEXPAY_WEBHOOK_SECRET = env("FEEXPAY_WEBHOOK_SECRET", "")
FEEXPAY_WEBHOOK_TOKEN = env("FEEXPAY_WEBHOOK_TOKEN", "")
FEEXPAY_SANDBOX = "sandbox" in FEEXPAY_BASE_URL
# Mobile Money networks offered to customers (FeexPay channel codes).
FEEXPAY_CHANNELS = env_list(
    "FEEXPAY_CHANNELS",
    "mtn,moov,celtiis_bj,togocom_tg,moov_tg,mtn_ci,moov_ci,orange_ci,wave_ci",
)
FEEXPAY_CARD_ENABLED = env_bool("FEEXPAY_CARD_ENABLED", True)
FEEXPAY_TIMEOUT_SECONDS = int(env("FEEXPAY_TIMEOUT_SECONDS", "30"))


# --------------------------------------------------------------------------- #
# Assistant IA (Claude) et photos libres (Pexels)
# --------------------------------------------------------------------------- #
# Clé de l'API Claude : vide → l'assistant est « pas encore disponible » (rien ne se vend).
ANTHROPIC_API_KEY = env("ANTHROPIC_API_KEY", "")
AI_MODEL = env("AI_MODEL", "claude-opus-5-5").strip()
# Clé Pexels : vide → recherche de photos indisponible.
PEXELS_API_KEY = env("PEXELS_API_KEY", "")
# "simulation" : réponses fictives sans appel à Claude, pour le développement et
# les captures de la documentation. Refusée (ignorée) dès que DJANGO_DEBUG=False.
AI_PROVIDER = env("AI_PROVIDER", "").strip().lower()
if AI_PROVIDER == "simulation" and not DEBUG:
    import warnings

    warnings.warn("AI_PROVIDER=simulation est ignoré : DJANGO_DEBUG est faux (production).")
    AI_PROVIDER = ""
AI_SIMULATION_ALLOWED = DEBUG and AI_PROVIDER == "simulation"


# --------------------------------------------------------------------------- #
# Cache (compteurs anti-abus de la connexion et du formulaire de contact,
# chiffres de l'accueil, page /documentation)
# --------------------------------------------------------------------------- #
# Fichiers sur disque : partagés par tous les processus de l'API (en production,
# plusieurs processus tournent ; un cache en mémoire compterait par processus).
# CACHE_DIR vide : dossier tmp/cache de l'API (tmp/ est conservé d'un déploiement
# à l'autre). Un chemin relatif part du dossier de l'API.
CACHE_DIR = Path(env("CACHE_DIR", "tmp/cache"))
if not CACHE_DIR.is_absolute():
    CACHE_DIR = BASE_DIR / CACHE_DIR
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.filebased.FileBasedCache",
        "LOCATION": str(CACHE_DIR),
        "OPTIONS": {"MAX_ENTRIES": 5000},
    }
}


# --------------------------------------------------------------------------- #
# Internationalization & static
# --------------------------------------------------------------------------- #
LANGUAGE_CODE = "fr-fr"
# L'API reçoit et renvoie les dates en UTC ; chaque navigateur les affiche à son heure.
TIME_ZONE = "UTC"
# Fuseau de l'académie : heures écrites aux personnes (emails des sessions en direct,
# date des certificats, activité par jour du tableau de bord). Voir config/academy_time.py.
ACADEMY_TIME_ZONE = env("ACADEMY_TIME_ZONE", "Africa/Porto-Novo")

# Code d'accès de la page /documentation (documentation fonctionnelle).
# Vide : la page reste fermée. Se règle dans le .env, jamais dans le dépôt.
DOCUMENTATION_ACCESS_CODE = env("DOCUMENTATION_ACCESS_CODE", "")
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
