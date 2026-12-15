"""Heure de l'académie (19g).

L'API garde les dates en UTC. Ce module sert seulement aux heures écrites aux
personnes : emails des sessions en direct, date des certificats, activité par
jour du tableau de bord. Le fuseau vient du réglage ACADEMY_TIME_ZONE.
"""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.conf import settings
from django.utils import timezone

logger = logging.getLogger(__name__)

DEFAULT_ACADEMY_TIME_ZONE = "Africa/Porto-Novo"


def academy_tz() -> ZoneInfo:
    """Le fuseau réglé ; une valeur inconnue ne casse rien, elle retombe sur Porto-Novo."""
    name = getattr(settings, "ACADEMY_TIME_ZONE", "") or DEFAULT_ACADEMY_TIME_ZONE
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        logger.warning("ACADEMY_TIME_ZONE inconnu (%s) : %s utilisé.", name, DEFAULT_ACADEMY_TIME_ZONE)
        return ZoneInfo(DEFAULT_ACADEMY_TIME_ZONE)


def academy_localtime(value: datetime) -> datetime:
    return timezone.localtime(value, academy_tz())


def academy_today() -> date:
    return timezone.localdate(timezone=academy_tz())


def format_academy_datetime(value: datetime) -> str:
    """« 16/12/2026 à 19:00 (heure de Porto-Novo, UTC+1) » : l'heure et son fuseau."""
    local = academy_localtime(value)
    offset = local.utcoffset() or timedelta(0)
    minutes = int(offset.total_seconds() // 60)
    sign = "+" if minutes >= 0 else "-"
    hours, rest = divmod(abs(minutes), 60)
    utc = "UTC" if minutes == 0 else f"UTC{sign}{hours}" + (f":{rest:02d}" if rest else "")
    zone = str(local.tzinfo)
    label = f"heure de {zone.split('/')[-1].replace('_', ' ')}, {utc}" if "/" in zone else utc
    return f"{local:%d/%m/%Y à %H:%M} ({label})"
