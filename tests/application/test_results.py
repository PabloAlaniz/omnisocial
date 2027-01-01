"""Qué hace el núcleo con cada error de una red: la negativa que devuelve y el nombre con que lo cuenta.

Es una sola decisión con tres lectores (los casos de uso, la observación y el contrato de las redes). Acá
queda escrita una vez, para todas las clases de error, y los tres tienen que coincidir con ella.
"""

from __future__ import annotations

import pytest

from omnisocial.application.observing import error_name
from omnisocial.application.results import Refusal, refusal_for
from omnisocial.domain.errors import (
    ErrorKind,
    NotPublished,
    OmnisocialError,
    PermissionMissing,
    ProviderError,
    QuotaExhausted,
    TokenRejected,
)
from omnisocial.domain.provider import Capability
from omnisocial.domain.spec import ErrorTable
from omnisocial.testing.contract import _REFUSAL
from tests.fakes import FAKE

# Lo que dice la tabla de una red, la negativa que devuelve el núcleo (`None`: lanza la excepción) y el
# nombre con que se cuenta. Un token muerto no es una negativa de `refusal_for`: invalida la conexión.
BY_KIND: dict[ErrorKind, tuple[Refusal | None, str]] = {
    ErrorKind.TOKEN_DEAD: (None, "token_dead"),
    ErrorKind.MISSING_PERMISSION: (Refusal.MISSING_PERMISSION, "missing_permission"),
    ErrorKind.RATE_LIMITED: (Refusal.RATE_LIMITED, "rate_limited"),
    ErrorKind.QUOTA_EXHAUSTED: (Refusal.QUOTA_EXHAUSTED, "quota_exhausted"),
    ErrorKind.INVALID_REQUEST: (None, "invalid_request"),
    ErrorKind.TRANSIENT: (None, "transient"),
    ErrorKind.UNKNOWN: (None, "unknown"),
}


def _said(kind: ErrorKind) -> OmnisocialError:
    """El error que arma una red cuando su tabla dice esa clase."""
    return ErrorTable(codes={"codigo": kind}).error(FAKE, "no", code="codigo", retry_after=30.0)


def _refusal(error: OmnisocialError) -> Refusal | None:
    if not isinstance(error, ProviderError):
        return None
    refused = refusal_for(error, Capability.CONTENT)
    return refused.reason if refused is not None else None


def test_ninguna_clase_de_error_queda_sin_decidir() -> None:
    assert set(BY_KIND) == set(ErrorKind)


@pytest.mark.parametrize("kind", list(ErrorKind))
def test_lo_que_dice_la_tabla_de_una_red_termina_en_su_negativa_y_su_nombre(kind: ErrorKind) -> None:
    error = _said(kind)
    assert (_refusal(error), error_name(error)) == BY_KIND[kind]


@pytest.mark.parametrize(
    ("error", "refusal", "name"),
    [
        # Un adaptador también las lanza sin pasar por su tabla, y entonces no anota la clase de error.
        (PermissionMissing(FAKE, "falta un permiso"), Refusal.MISSING_PERMISSION, "missing_permission"),
        (QuotaExhausted(FAKE, "sin cupo"), Refusal.QUOTA_EXHAUSTED, "quota_exhausted"),
        (NotPublished(FAKE, "se cortó la subida"), Refusal.NOT_PUBLISHED, "not_published"),
        (TokenRejected(FAKE, "revocado"), None, "token_dead"),
    ],
)
def test_la_clase_de_la_excepcion_alcanza(error: OmnisocialError, refusal: Refusal | None, name: str) -> None:
    assert (_refusal(error), error_name(error)) == (refusal, name)


def test_un_limite_de_uso_trae_cuanto_esperar() -> None:
    limited = _said(ErrorKind.RATE_LIMITED)
    assert isinstance(limited, ProviderError)
    refused = refusal_for(limited, Capability.COMMENTS)
    assert refused is not None
    assert (refused.retry_after, refused.capability, refused.detail) == (30.0, Capability.COMMENTS, "no")


def test_el_contrato_de_las_redes_espera_lo_mismo() -> None:
    expected = {kind: refusal for kind, (refusal, _) in BY_KIND.items() if refusal is not None}
    assert {**expected, ErrorKind.TOKEN_DEAD: Refusal.CONNECTION_INVALID} == _REFUSAL
