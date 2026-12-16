"""
Test settings: same as production but with an in-memory SQLite database
and fast password hashing. Loaded via DJANGO_SETTINGS_MODULE in pytest.ini.
"""
from .settings import *  # noqa: F401,F403

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": ":memory:",
    }
}


# Skip running migrations: create tables directly from current models
class _DisableMigrations:
    def __contains__(self, item):
        return True

    def __getitem__(self, item):
        return None


MIGRATION_MODULES = _DisableMigrations()

# Speed up password hashing during tests
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

# Email backend captured in memory
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"

# Avoid relying on real Jitsi credentials
JITSI_APP_ID = ""
JITSI_DOMAIN = "8x8.test"
JITSI_JWT = ""
JITSI_KID = ""
JITSI_PRIVATE_KEY = ""

# Payments: the API tests use the simulated checkout; FeexPay calls are mocked.
PAYMENT_PROVIDER = "simulation"
PAYMENT_SIMULATION_ALLOWED = True
FEEXPAY_BASE_URL = "https://sandbox-api.feexpay.test"
FEEXPAY_API_KEY = "test_key_unit"
FEEXPAY_SHOP_ID = "shop-unit"
FEEXPAY_WEBHOOK_SECRET = ""
FEEXPAY_WEBHOOK_TOKEN = ""
FEEXPAY_SANDBOX = True

# Cache en mémoire : chaque test repart d'un cache vide (conftest.py), sans
# fichiers sur disque.
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}

# Assistant IA : jamais de clé réelle ni d'appel réseau dans les tests (chaque
# test règle ce dont il a besoin ; les appels à Claude et Pexels sont simulés).
ANTHROPIC_API_KEY = ""
AI_MODEL = "claude-opus-5-5"
PEXELS_API_KEY = ""
AI_PROVIDER = ""
AI_SIMULATION_ALLOWED = False
AI_SIMULATION_DELAY_SECONDS = 0
