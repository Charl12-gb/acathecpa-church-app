"""
Appel à l'API Claude (SDK officiel ``anthropic``).

- modèle settings.AI_MODEL, clé settings.ANTHROPIC_API_KEY passée au client ;
- streaming + get_final_message() ; sortie structurée par output_config.format ;
- effort par action, pas de paramètre thinking (toujours actif sur Opus 5.5) ;
- repli serveur en cas de refus (bêta server-side-fallback-2026-07-01, "default") ;
- 100 s par requête, 1 nouvel essai au plus ;
- stop_reason vérifié avant de lire la réponse.

Les erreurs sont traduites en AIError (code et message français de l'API). Le
texte des cours n'est jamais journalisé : seulement l'action, le code et
l'identifiant de requête de Claude.
"""
from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass, field

from django.conf import settings

logger = logging.getLogger(__name__)

REQUEST_TIMEOUT_SECONDS = 100.0
MAX_RETRIES = 1
FALLBACK_BETA = "server-side-fallback-2026-07-01"

REFUSED = "Claude n'a pas pu traiter cette demande. Aucun crédit n'a été débité."
FAILED = "Claude n'a pas répondu correctement. Aucun crédit n'a été débité. Réessayez."
UNAVAILABLE = (
    "Le service de rédaction ne répond pas pour le moment. Aucun crédit n'a été débité. "
    "Réessayez dans quelques minutes."
)
NOT_CONFIGURED = "L'assistant IA n'est pas encore disponible. Réessayez plus tard."


class AIError(Exception):
    code = "AI_FAILED"
    http_status = 502
    message = FAILED

    def __init__(self, detail: str = "", *, request_id: str = "") -> None:
        super().__init__(detail or self.code)
        self.request_id = request_id or ""


class AIRefused(AIError):
    code = "AI_REFUSED"
    http_status = 422
    message = REFUSED


class AIFailed(AIError):
    code = "AI_FAILED"
    http_status = 502
    message = FAILED


class AIUnavailable(AIError):
    code = "AI_UNAVAILABLE"
    http_status = 503
    message = UNAVAILABLE


class AINotConfigured(AIError):
    code = "AI_NOT_CONFIGURED"
    http_status = 503
    message = NOT_CONFIGURED


@dataclass
class Completion:
    data: dict
    model: str
    request_id: str = ""
    tokens: dict = field(default_factory=dict)


def _client():
    import anthropic

    return anthropic.Anthropic(
        api_key=settings.ANTHROPIC_API_KEY,
        timeout=REQUEST_TIMEOUT_SECONDS,
        max_retries=MAX_RETRIES,
    )


def _tokens(usage) -> dict:
    if usage is None:
        return {}
    return {
        "input_tokens": getattr(usage, "input_tokens", 0) or 0,
        "output_tokens": getattr(usage, "output_tokens", 0) or 0,
        "cache_read_tokens": getattr(usage, "cache_read_input_tokens", 0) or 0,
        "cache_write_tokens": getattr(usage, "cache_creation_input_tokens", 0) or 0,
    }


def _translate(exc: Exception, action: str) -> AIError:
    """Erreur du SDK → erreur de l'API (crédits rendus par l'appelant)."""
    import anthropic

    request_id = getattr(exc, "request_id", None) or ""
    if isinstance(exc, (anthropic.AuthenticationError, anthropic.PermissionDeniedError)):
        logger.error("Claude refuse la clé de l'API (%s, action %s, requête %s)",
                     type(exc).__name__, action, request_id)
        return AINotConfigured(type(exc).__name__, request_id=request_id)
    if isinstance(exc, anthropic.APIConnectionError):  # délai dépassé compris
        logger.warning("Claude injoignable (%s, action %s)", type(exc).__name__, action)
        return AIUnavailable(type(exc).__name__, request_id=request_id)
    if isinstance(exc, anthropic.APIStatusError):
        status = getattr(exc, "status_code", 0) or 0
        error_type = getattr(exc, "type", None) or ""
        if (
            status in (429, 529) or status >= 500
            or isinstance(exc, (anthropic.RateLimitError, anthropic.PaymentRequiredError))
            or error_type in ("overloaded_error", "api_error", "rate_limit_error")
        ):
            log = logger.error if isinstance(exc, anthropic.PaymentRequiredError) else logger.warning
            log("Claude indisponible (HTTP %s %s, action %s, requête %s)", status, error_type, action, request_id)
            return AIUnavailable(f"HTTP_{status}", request_id=request_id)
        logger.error("Claude a refusé la requête (HTTP %s %s, action %s, requête %s)",
                     status, error_type, action, request_id)
        return AIFailed(f"HTTP_{status}", request_id=request_id)
    logger.exception("Erreur inattendue lors de l'appel à Claude (action %s)", action)
    return AIFailed(type(exc).__name__)


def complete(
    *,
    action: str,
    system: str,
    prompt: str,
    schema: dict,
    max_tokens: int,
    effort: str,
) -> Completion:
    """Une demande à Claude ; renvoie l'objet JSON conforme à ``schema``."""
    import anthropic

    if not settings.ANTHROPIC_API_KEY:
        raise AINotConfigured("no key")
    model = (settings.AI_MODEL or "").strip() or "claude-opus-5-5"
    started = time.monotonic()
    request_id = ""
    try:
        with _client().beta.messages.stream(
            model=model,
            max_tokens=max_tokens,
            betas=[FALLBACK_BETA],
            fallbacks="default",
            # Partie fixe d'un appel à l'autre : mise en cache.
            system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            messages=[{"role": "user", "content": prompt}],
            output_config={
                "effort": effort,
                "format": {"type": "json_schema", "schema": schema},
            },
        ) as stream:
            request_id = getattr(stream, "request_id", None) or ""
            for _event in stream:
                # Hébergement derrière un proxy : jamais plus de 100 s au total.
                if time.monotonic() - started > REQUEST_TIMEOUT_SECONDS:
                    logger.warning("Claude trop long (action %s, requête %s)", action, request_id)
                    raise AIUnavailable("TIMEOUT", request_id=request_id)
            message = stream.get_final_message()
    except AIError:
        raise
    except anthropic.AnthropicError as exc:
        raise _translate(exc, action) from None
    except Exception as exc:  # erreur imprévue (réponse illisible…)
        raise _translate(exc, action) from None

    tokens = _tokens(getattr(message, "usage", None))
    served_by = getattr(message, "model", None) or model
    # stop_reason d'abord : un refus a un contenu vide ou partiel.
    stop_reason = getattr(message, "stop_reason", None)
    if stop_reason == "refusal":
        details = getattr(message, "stop_details", None)
        logger.warning("Claude a décliné (action %s, catégorie %s, requête %s)",
                       action, getattr(details, "category", None), request_id)
        raise AIRefused("refusal", request_id=request_id)
    if stop_reason == "max_tokens":
        logger.warning("Réponse de Claude tronquée (action %s, max_tokens %s, requête %s)",
                       action, max_tokens, request_id)
        raise AIFailed("max_tokens", request_id=request_id)
    if stop_reason not in ("end_turn", "stop_sequence"):
        logger.warning("Fin de réponse inattendue (action %s, %s, requête %s)", action, stop_reason, request_id)
        raise AIFailed(f"stop_{stop_reason}", request_id=request_id)

    text = "".join(
        getattr(block, "text", "") for block in (message.content or []) if getattr(block, "type", "") == "text"
    )
    try:
        data = json.loads(text)
    except ValueError:
        logger.warning("JSON invalide de Claude (action %s, requête %s)", action, request_id)
        raise AIFailed("invalid_json", request_id=request_id) from None
    if not isinstance(data, dict):
        raise AIFailed("invalid_json", request_id=request_id)
    return Completion(data=data, model=served_by, request_id=request_id, tokens=tokens)
