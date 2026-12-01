"""Configuración de la app de Mailchimp."""

from __future__ import annotations

from dataclasses import dataclass, field

from omnisocial.network import ProviderId

MAILCHIMP = ProviderId("mailchimp")

MAILCHIMP_AUDIENCE = "mailchimp_audience"
"""Una audiencia (lista) de la cuenta. Los envíos y las métricas son de una audiencia."""

AUTHORIZE_URL = "https://login.mailchimp.com/oauth2/authorize"
TOKEN_URL = "https://login.mailchimp.com/oauth2/token"  # noqa: S105  # es una URL, no una clave
METADATA_URL = "https://login.mailchimp.com/oauth2/metadata"
"""Dice en qué centro de datos está la cuenta de un token de OAuth."""

API_VERSION = "3.0"
"""La versión de la API contra la que está escrito y probado el adaptador. De acá salen las URLs y el
`ApiPin` de `spec.py`: subirla es cambiar esta línea (ver `docs/versiones-de-api.md`)."""
API_BASE = f"https://{{dc}}.api.mailchimp.com/{API_VERSION}"
"""Cada cuenta vive en un centro de datos (`us21`), que va en el nombre del servidor."""

LOGIN_SCOPES: tuple[str, ...] = ()
CONNECT_SCOPES: tuple[str, ...] = ()
"""Mailchimp no reparte el acceso en permisos: un token da acceso a toda la cuenta."""

PAGE_SIZE = 200


@dataclass(frozen=True, slots=True)
class MailchimpConfig:
    """Sin `client_id` no hay diálogo de OAuth: la cuenta se conecta cargando una clave de API."""

    client_id: str | None = None
    client_secret: str | None = field(default=None, repr=False)
    authorize_url: str = AUTHORIZE_URL
    token_url: str = TOKEN_URL
    metadata_url: str = METADATA_URL
    api_base: str = API_BASE
    page_size: int = PAGE_SIZE
    """Cuántos elementos se piden por página en los listados."""
