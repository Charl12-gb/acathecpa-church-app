"""
Django settings for the ACATHECPA project (DRF migration from FastAPI).
"""
import os
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def env_bool(name: str, default: bool = False) -> bool:
    return os.getenv(name, str(default)).lower() in {"1", "true", "yes", "on"}


def env_list(name: str, default: str = "") -> list[str]:
    raw = os.getenv(name, default)
    return [item.strip() for item in raw.split(",") if item.strip()]


# --------------------------------------------------------------------------- #
# Core
# --------------------------------------------------------------------------- #
SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "insecure-dev-secret-change-me")
DEBUG = env_bool("DJANGO_DEBUG", True)
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")

PROJECT_NAME = os.getenv("PROJECT_NAME", "ACATHECPA")
PROJECT_VERSION = os.getenv("PROJECT_VERSION", "1.0.0")
FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:5173")

# Signataire affiché sur les certificats (nom et fonction).
CERTIFICATE_SIGNATORY_NAME = os.getenv("CERTIFICATE_SIGNATORY_NAME", "").strip()
CERTIFICATE_SIGNATORY_TITLE = os.getenv("CERTIFICATE_SIGNATORY_TITLE", "Directeur académique").strip()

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
        "NAME": os.getenv("DB_NAME", "acathecpa"),
        "USER": os.getenv("DB_USER", "root"),
        "PASSWORD": os.getenv("DB_PASSWORD", ""),
        "HOST": os.getenv("DB_HOST", "127.0.0.1"),
        "PORT": os.getenv("DB_PORT", "3306"),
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

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
     "OPTIONS": {"min_length": 8}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]


# --------------------------------------------------------------------------- #
# REST Framework
# --------------------------------------------------------------------------- #
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": (
        "rest_framework_simplejwt.authentication.JWTAuthentication",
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
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(
        minutes=int(os.getenv("ACCESS_TOKEN_LIFETIME_MINUTES", 30))
    ),
    "REFRESH_TOKEN_LIFETIME": timedelta(
        days=int(os.getenv("REFRESH_TOKEN_LIFETIME_DAYS", 7))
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
EMAIL_HOST = os.getenv("EMAIL_HOST", "")
EMAIL_PORT = int(os.getenv("EMAIL_PORT", 587))
EMAIL_HOST_USER = os.getenv("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.getenv("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", True)
EMAIL_USE_SSL = env_bool("EMAIL_USE_SSL", False)
DEFAULT_FROM_EMAIL = os.getenv("DEFAULT_FROM_EMAIL", "no-reply@acathecpa.local")
EMAIL_FROM_NAME = os.getenv("EMAIL_FROM_NAME", PROJECT_NAME)
CONTACT_EMAIL = os.getenv("CONTACT_EMAIL", DEFAULT_FROM_EMAIL)


# --------------------------------------------------------------------------- #
# Password reset token
# --------------------------------------------------------------------------- #
PASSWORD_RESET_TOKEN_LIFETIME_MINUTES = int(
    os.getenv("PASSWORD_RESET_TOKEN_LIFETIME_MINUTES", 15)
)


# --------------------------------------------------------------------------- #
# Jitsi / JaaS (live sessions)
# --------------------------------------------------------------------------- #
JITSI_APP_ID = os.getenv("JITSI_APP_ID", "")
JITSI_JWT = os.getenv("JITSI_JWT", "")
JITSI_DOMAIN = os.getenv("JITSI_DOMAIN", "8x8.vc")
# Per-user tokens (recommended): API key id "vpaas-magic-cookie-…/xxxxxx" and its
# RSA private key (PEM text with \n, or a path to the .pk file).
JITSI_KID = os.getenv("JITSI_KID", "")
JITSI_PRIVATE_KEY = os.getenv("JITSI_PRIVATE_KEY", "")


# --------------------------------------------------------------------------- #
# Payments
# --------------------------------------------------------------------------- #
# "feexpay" (default): Mobile Money / card through FeexPay; a payment is only
#   marked as paid after the server has checked it with FeexPay's API.
# "simulation": the student confirms the payment himself (no money moves). Only
#   possible in development (DJANGO_DEBUG=True): refused in production.
PAYMENT_PROVIDER = os.getenv("PAYMENT_PROVIDER", "feexpay").strip().lower()
PAYMENT_SIMULATION_ALLOWED = DEBUG and PAYMENT_PROVIDER == "simulation"

# FeexPay (https://docs.feexpay.me). Sandbox: https://sandbox-api.feexpay.me with
# a "test_key_…" key from https://sandbox-app.feexpay.me ; production:
# https://api-v2.feexpay.me with the "fp_…" key, after KYC.
FEEXPAY_BASE_URL = os.getenv("FEEXPAY_BASE_URL", "https://sandbox-api.feexpay.me").rstrip("/")
FEEXPAY_API_KEY = os.getenv("FEEXPAY_API_KEY", "")
FEEXPAY_SHOP_ID = os.getenv("FEEXPAY_SHOP_ID", "")
# Webhook (menu "Webhook" of the FeexPay dashboard → <API>/api/v1/payments/webhook/feexpay).
# HMAC secret "fxp_whsec_…" or, failing that, the Bearer value configured there.
# Even without them a webhook cannot mark a payment as paid: the server always
# re-checks the transaction with FeexPay's API.
FEEXPAY_WEBHOOK_SECRET = os.getenv("FEEXPAY_WEBHOOK_SECRET", "")
FEEXPAY_WEBHOOK_TOKEN = os.getenv("FEEXPAY_WEBHOOK_TOKEN", "")
FEEXPAY_SANDBOX = "sandbox" in FEEXPAY_BASE_URL
# Mobile Money networks offered to customers (FeexPay channel codes).
FEEXPAY_CHANNELS = env_list(
    "FEEXPAY_CHANNELS",
    "mtn,moov,celtiis_bj,togocom_tg,moov_tg,mtn_ci,moov_ci,orange_ci,wave_ci",
)
FEEXPAY_CARD_ENABLED = env_bool("FEEXPAY_CARD_ENABLED", True)
FEEXPAY_TIMEOUT_SECONDS = int(os.getenv("FEEXPAY_TIMEOUT_SECONDS", 30))


# --------------------------------------------------------------------------- #
# Internationalization & static
# --------------------------------------------------------------------------- #
LANGUAGE_CODE = "fr-fr"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
