"""Leer lo que responde una red sin confiar en su forma.

Una API puede mandar `null` donde se esperaba un texto, un número donde se esperaba una lista o una fecha
que no cabe en el calendario. Estas funciones devuelven el valor si tiene la forma pedida y, si no, un
vacío (`None`, `{}`, `[]`): un dato mal formado de afuera nunca termina en excepción.

Cada red las importa de acá en vez de escribir las suyas, así una corrección llega a todas a la vez.
"""

from __future__ import annotations

import math
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime


def as_dict(value: object) -> dict[str, object]:
    return value if isinstance(value, dict) else {}


def as_list(value: object) -> list[dict[str, object]]:
    """Los objetos de una lista; lo que no es un objeto se descarta."""
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def as_str(value: object) -> str | None:
    """Un texto no vacío."""
    return value if isinstance(value, str) and value else None


def as_id(value: object) -> str | None:
    """Un id, que algunas redes mandan como texto y otras como número."""
    if isinstance(value, int) and not isinstance(value, bool):
        return str(value)
    return as_str(value)


def as_int(value: object) -> int | None:
    """Un entero. `True` no cuenta como 1."""
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def as_count(value: object) -> int | None:
    """Un entero no negativo, que algunas redes mandan como texto (`"42"`)."""
    if isinstance(value, str):
        return int(value) if value.isdecimal() else None
    return as_int(value)


def as_number(value: object) -> float | None:
    """Un número finito.

    El JSON que decodifica Python acepta `Infinity` y `NaN`: no son una métrica ni una espera.
    """
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def parse_iso(value: object) -> datetime | None:
    """Una fecha ISO 8601, en UTC. Si viene sin zona, se la toma como UTC."""
    text = as_str(value)
    if text is None:
        return None
    try:
        moment = datetime.fromisoformat(text)
    except ValueError:
        return None
    return moment.astimezone(UTC) if moment.tzinfo is not None else moment.replace(tzinfo=UTC)


def http_date(value: object) -> datetime | None:
    """Una fecha HTTP (RFC 9110 §5.6.7), en UTC: `Sun, 06 Nov 1994 08:49:37 GMT`.

    También acepta las dos formas viejas que el RFC obliga a leer (RFC 850 y la de `asctime`). Una fecha
    HTTP siempre está en GMT: las que llegan sin zona se toman como UTC.
    """
    text = as_str(value)
    if text is None:
        return None
    try:
        moment = parsedate_to_datetime(text)
    except ValueError:
        return None
    return moment.astimezone(UTC) if moment.tzinfo is not None else moment.replace(tzinfo=UTC)


def from_epoch(seconds: object) -> datetime | None:
    """Segundos desde 1970, en UTC. Un número que no cabe en una fecha no es una fecha."""
    if isinstance(seconds, bool) or not isinstance(seconds, int | float):
        return None
    try:
        return datetime.fromtimestamp(seconds, UTC)
    except (ValueError, OverflowError, OSError):
        return None
