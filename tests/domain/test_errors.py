"""Un pedido que la red rechazó antes de crear nada: la publicación seguro no salió."""

from __future__ import annotations

import pytest

from omnisocial.domain.errors import (
    ErrorKind,
    NotPublished,
    OmnisocialError,
    ProviderError,
    TokenRejected,
    not_published,
)
from omnisocial.domain.provider import ProviderId

RED = ProviderId("red")


@pytest.mark.parametrize(
    "error",
    [
        TokenRejected(RED, "venció"),
        ProviderError(RED, "falta un permiso", kind=ErrorKind.MISSING_PERMISSION),
        ProviderError(RED, "muy seguido", kind=ErrorKind.RATE_LIMITED),
        ProviderError(RED, "sin cuota", kind=ErrorKind.QUOTA_EXHAUSTED),
        ProviderError(RED, "contenido rechazado", kind=ErrorKind.INVALID_REQUEST),
    ],
)
def test_un_error_que_ya_dice_por_que_sigue_como_vino(error: OmnisocialError) -> None:
    assert not_published(RED, error, status=400) is error


@pytest.mark.parametrize(
    "error", [ProviderError(RED, "algo raro"), ProviderError(RED, "caída", kind=ErrorKind.TRANSIENT)]
)
def test_cualquier_otro_dice_que_no_salio(error: ProviderError) -> None:
    result = not_published(RED, error, status=409)
    assert isinstance(result, NotPublished)
    assert (result.provider, str(result), result.status) == (RED, str(error), 409)


def test_cada_red_puede_decir_cuales_explican_el_motivo() -> None:
    quota = ProviderError(RED, "sin cuota", kind=ErrorKind.QUOTA_EXHAUSTED)
    assert isinstance(not_published(RED, quota, says_why=frozenset({ErrorKind.RATE_LIMITED})), NotPublished)
