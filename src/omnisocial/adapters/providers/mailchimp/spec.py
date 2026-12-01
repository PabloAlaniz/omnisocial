"""La descripción de Mailchimp: su OAuth, sus capacidades y qué quiere decir cada error."""

from __future__ import annotations

from datetime import date

from omnisocial.adapters.providers.mailchimp.config import (
    API_VERSION,
    AUTHORIZE_URL,
    MAILCHIMP,
    MAILCHIMP_AUDIENCE,
    TOKEN_URL,
)
from omnisocial.domain.spec import ApiPin
from omnisocial.network import Capability, ErrorKind, ErrorTable, NetworkSpec, OAuthSpec

# Mailchimp responde con un `problem+json`; lo que distingue un error de otro es su `title`.
ERRORS = ErrorTable(
    codes={
        # La clave fue borrada o desactivada, o la persona le quitó el acceso a la app.
        "API Key Invalid": ErrorKind.TOKEN_DEAD,
        # El token es de una cuenta que está en otro centro de datos: tal como se guardó, no sirve.
        "Wrong Datacenter": ErrorKind.TOKEN_DEAD,
        # El usuario de la clave no tiene un rol que deje ver eso.
        "Forbidden": ErrorKind.MISSING_PERMISSION,
        "Too Many Requests": ErrorKind.RATE_LIMITED,
    },
    # Mailchimp solo responde 401 cuando falta la clave o no vale (`APIKeyMissing`, `APIKeyInvalid`): acá
    # un 401 sí es un token muerto, aunque el título cambie. Un 403 no: puede ser un rol sin acceso.
    statuses={401: ErrorKind.TOKEN_DEAD},
)

AUDIENCE_CAPABILITIES = frozenset({Capability.CONTENT, Capability.INSIGHTS, Capability.POST_INSIGHTS})


def oauth_spec(*, authorize_url: str = AUTHORIZE_URL, token_url: str = TOKEN_URL) -> OAuthSpec:
    """Sin PKCE y sin permisos. El token no vence ni se renueva."""
    return OAuthSpec(authorize_url=authorize_url, token_url=token_url, pkce=False)


SPEC = NetworkSpec(
    id=MAILCHIMP,
    name="Mailchimp",
    capabilities=frozenset(
        {
            Capability.LOGIN,
            Capability.ASSETS,
            Capability.CONTENT,
            Capability.INSIGHTS,
            Capability.POST_INSIGHTS,
        }
    ),
    assets={MAILCHIMP_AUDIENCE: AUDIENCE_CAPABILITIES},
    errors=ERRORS,
    oauth=oauth_spec(),
    docs="docs/mailchimp.md",
    api=ApiPin(
        API_VERSION,
        reviewed=date(2026, 11, 30),
        changelog="https://mailchimp.com/developer/release-notes/",
    ),
)
