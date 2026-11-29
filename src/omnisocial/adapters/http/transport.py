"""El transporte que usan los adaptadores de redes. Se reemplaza en tests sin red de verdad."""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol

from omnisocial.adapters.http.payload import from_epoch, parse_iso
from omnisocial.domain.errors import OmnisocialError

Params = Mapping[str, str | int]

_CLIENT_ERROR = 400
_SERVER_ERROR = 500
_SUMMARY_LENGTH = 300


class TransportError(OmnisocialError):
    """No hubo respuesta: la conexión falló, se cortó o venció el tiempo de espera."""


@dataclass(frozen=True, slots=True)
class HttpResponse:
    status: int
    data: object = None
    """El cuerpo ya decodificado como JSON, o `None` si no era JSON."""
    text: str = field(default="", repr=False)
    headers: Mapping[str, str] = field(default_factory=dict, repr=False)

    @property
    def failed(self) -> bool:
        """La red respondió con un error (4xx o 5xx)."""
        return self.status >= _CLIENT_ERROR

    @property
    def rejected(self) -> bool:
        """Un 4xx: la red rechazó el pedido y no hizo nada. Un 5xx no lo asegura."""
        return _CLIENT_ERROR <= self.status < _SERVER_ERROR

    def summary(self) -> str:
        """El comienzo del cuerpo, para el mensaje de un error que la red no explicó.

        Una red que manda el token en la URL usa `status_summary`: la página de error de un proxy puede
        repetir la URL en el cuerpo, y el mensaje de un error nunca lleva el token.
        """
        return self.text[:_SUMMARY_LENGTH] or self.status_summary()

    def status_summary(self) -> str:
        """Solo el estado, sin nada del cuerpo."""
        return f"HTTP {self.status}"

    def header(self, name: str) -> str | None:
        """Las cabeceras HTTP no distinguen mayúsculas."""
        wanted = name.lower()
        return next((value for key, value in self.headers.items() if key.lower() == wanted), None)

    def header_seconds(self, name: str) -> float | None:
        """Los segundos que dice una cabecera, si es un número finito. Uno negativo se lee como cero.

        `float` acepta `inf` y `nan`: una espera infinita, o una que no es un número, no es una espera.
        """
        value = self.header(name)
        try:
            seconds = float(value) if value is not None else None
        except ValueError:
            return None
        return max(0.0, seconds) if seconds is not None and math.isfinite(seconds) else None

    def seconds_until(self, name: str, now: datetime) -> float | None:
        """Los segundos que faltan para la hora que dice una cabecera, en segundos desde 1970 (X, Bluesky) o
        como fecha ISO (Mastodon). Una hora pasada da cero."""
        value = self.header(name)
        moment = from_epoch(int(value)) if value is not None and value.isdecimal() else parse_iso(value)
        return max(0.0, (moment - now).total_seconds()) if moment is not None else None

    def retry_after(self) -> float | None:
        """Los segundos de la cabecera `Retry-After`, si la red la mandó como número."""
        return self.header_seconds("retry-after")


class HttpTransport(Protocol):
    async def request(
        self,
        method: str,
        url: str,
        *,
        params: Params | None = None,
        json: Mapping[str, object] | None = None,
        form: Mapping[str, str] | None = None,
        headers: Mapping[str, str] | None = None,
        retry_safe: str | None = None,
        content: bytes | None = None,
    ) -> HttpResponse:
        """Hace el pedido.

        `retry_safe` marca un POST que se puede repetir sin efectos (una lectura que la red obliga a pedir
        por POST, el canje de un código). Va el motivo, para que quien lea el código no tenga que adivinarlo.
        `content` es un cuerpo binario (una parte de un video, por ejemplo), en vez de `json` o `form`.
        Lanza `TransportError` si no hubo respuesta.
        """
        ...
