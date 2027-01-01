"""Resultados tipados de los casos de uso.

Cada caso de uso devuelve un éxito o una negativa con su motivo. El código que llama decide con un
`match` en vez de atrapar excepciones.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, tzinfo
from enum import StrEnum
from typing import Generic, TypeVar

from omnisocial.domain.asset import Asset
from omnisocial.domain.connection import Connection
from omnisocial.domain.errors import (
    NotPublished,
    PermissionMissing,
    ProviderError,
    QuotaExhausted,
    RateLimited,
)
from omnisocial.domain.identity import Identity
from omnisocial.domain.metrics import CanonicalMetric, MetricSeries
from omnisocial.domain.provider import Capability
from omnisocial.domain.publishing import DraftProblem
from omnisocial.domain.token import Token

T_co = TypeVar("T_co", covariant=True)
"""Covariante: un `Done[Sequence[Post]]` sirve donde se espera un `Done[Sequence[object]]`."""


class Refusal(StrEnum):
    RETURN_URL_NOT_ALLOWED = "return_url_not_allowed"
    OWNER_REQUIRED = "owner_required"
    UNKNOWN_STATE = "unknown_state"
    EXPIRED_STATE = "expired_state"
    ISSUER_MISMATCH = "issuer_mismatch"
    """La respuesta de la autorización la dio otro servidor que el del pedido (RFC 9207). Puede ser un ataque:
    el código no se canjea."""
    PROVIDER_DENIED = "provider_denied"
    NOT_FOUND = "not_found"
    CONNECTION_EXPIRED = "connection_expired"
    CONNECTION_INVALID = "connection_invalid"
    CONNECTION_REVOKED = "connection_revoked"
    NOT_SUPPORTED = "not_supported"
    ACTION_NOT_OFFERED = "action_not_offered"
    """La red no ofrece esa acción para ese activo (dar like a un comentario de Instagram, por ejemplo)."""
    MISSING_PERMISSION = "missing_permission"
    """Al token le falta un permiso: se resuelve volviendo a conectar la cuenta."""
    INVALID_HANDLE = "invalid_handle"
    """Lo que se pasó no es un nombre de cuenta válido para esa red."""
    VIEWER_REQUIRED = "viewer_required"
    """La red solo muestra cuentas ajenas a través de una cuenta propia, y no se indicó una que sirva."""
    PROFILE_NOT_FOUND = "profile_not_found"
    NO_ASSETS = "no_assets"
    """El token es válido pero no administra ningún activo: no se guarda."""
    OUTSIDE_REPLY_WINDOW = "outside_reply_window"
    NO_RECIPIENT = "no_recipient"
    INVALID_MESSAGE = "invalid_message"
    """El mensaje no entra en lo que acepta la red. `detail` dice por qué. No se llamó a la red."""
    RATE_LIMITED = "rate_limited"
    """La red pide bajar el ritmo. `retry_after` trae los segundos que pidió esperar, si lo dijo."""
    QUOTA_EXHAUSTED = "quota_exhausted"
    """Se acabó la cuota o el crédito de la app en la red. La conexión sigue sana."""
    SERVER_REQUIRED = "server_required"
    """La red es federada: hay que decir en qué servidor está la cuenta."""
    INVALID_SERVER = "invalid_server"
    """Lo que se pasó no es el nombre de un servidor público."""
    CREDENTIALS_REQUIRED = "credentials_required"
    """Falta un dato de la credencial. `detail` dice cuál."""
    UNKNOWN_LOOKUP = "unknown_lookup"
    """Ese tipo de activo no ofrece esa consulta auxiliar."""
    PARENT_REQUIRED = "parent_required"
    """La consulta depende de otra elección (las etiquetas, de la comunidad). `detail` dice de cuál."""
    INVALID_DRAFT = "invalid_draft"
    """El borrador no entra en ese activo. `problems` dice por qué. No se llamó a la red."""
    CONTENT_REJECTED = "content_rejected"
    """La red no aceptó el contenido. No salió, y repetirlo igual da lo mismo."""
    NOT_PUBLISHED = "not_published"
    """Falló antes de que la red creara nada (se cortó la subida, por ejemplo). Se puede reintentar."""


_REFUSAL_BY_ERROR: dict[type[ProviderError], Refusal] = {
    PermissionMissing: Refusal.MISSING_PERMISSION,
    RateLimited: Refusal.RATE_LIMITED,
    QuotaExhausted: Refusal.QUOTA_EXHAUSTED,
    NotPublished: Refusal.NOT_PUBLISHED,
}
"""Los errores de una red que son una decisión de negocio, y la negativa de cada uno.

Es el único lugar que lo dice. De acá salen también el nombre con que se cuenta cada error
(`application.observing`) y lo que el contrato común espera de cada red (`omnisocial.testing`): una clase
de error nueva se suma acá y los otros dos la siguen.
"""


@dataclass(frozen=True, slots=True)
class Refused:
    reason: Refusal
    detail: str | None = None
    return_url: str | None = None
    capability: Capability | None = None
    retry_after: float | None = None
    problems: tuple[DraftProblem, ...] = ()


def refusal_reason(error: BaseException) -> Refusal | None:
    """El motivo de la negativa que corresponde a un error, o `None` si no es una decisión de negocio."""
    return next((reason for kind, reason in _REFUSAL_BY_ERROR.items() if isinstance(error, kind)), None)


def refusal_for(error: ProviderError, capability: Capability) -> Refused | None:
    """La negativa que corresponde a un error de la red, o `None` si no es una decisión de negocio.

    Permiso faltante, límite de uso y cuota agotada no invalidan la conexión ni se arreglan reintentando en
    el momento: vuelven como negativa para que la app decida. Lo demás sigue siendo una excepción.
    """
    reason = refusal_reason(error)
    if reason is None:
        return None
    retry_after = error.retry_after if isinstance(error, RateLimited) else None
    return Refused(reason, detail=str(error), capability=capability, retry_after=retry_after)


# ── Autorización ────────────────────────────────────────────────────────────────────────────────


@dataclass(frozen=True, slots=True)
class AuthorizationStarted:
    url: str
    state: str


@dataclass(frozen=True, slots=True)
class LoggedIn:
    identity: Identity
    token: Token = field(repr=False)
    return_url: str | None = None


@dataclass(frozen=True, slots=True)
class Connected:
    connection: Connection
    assets: Sequence[Asset]
    return_url: str | None = None
    reconnected: bool = False


# ── Acceso ──────────────────────────────────────────────────────────────────────────────────────


@dataclass(frozen=True, slots=True)
class ValidToken:
    connection: Connection
    token: Token = field(repr=False)


@dataclass(frozen=True, slots=True)
class AssetAccess:
    asset: Asset
    token: Token = field(repr=False)


# ── Lecturas y acciones ─────────────────────────────────────────────────────────────────────────


@dataclass(frozen=True, slots=True)
class Done(Generic[T_co]):
    value: T_co


@dataclass(frozen=True, slots=True)
class InsightsRead:
    series: Sequence[MetricSeries]
    unresolved: Sequence[CanonicalMetric] = ()
    day_zone: tzinfo = UTC
    """En qué zona cierran los días de esa red: un punto diario termina a la medianoche de esa zona."""
