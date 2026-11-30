"""Cliente de la Marketing API de Mailchimp: el centro de datos, la autenticación y el sobre de errores."""

from __future__ import annotations

import re
from collections.abc import AsyncIterator

from omnisocial.adapters.providers.mailchimp.config import MAILCHIMP, MailchimpConfig
from omnisocial.adapters.providers.mailchimp.spec import ERRORS
from omnisocial.domain.errors import OmnisocialError
from omnisocial.network import (
    HttpResponse,
    HttpTransport,
    Params,
    Token,
    TokenRejected,
    as_count,
    as_dict,
    as_list,
    as_str,
    bearer,
    follow,
)

_DATACENTER = re.compile(r"[a-z]{2,4}\d{1,3}")
_ID = re.compile(r"[A-Za-z0-9]{1,64}")


def datacenter(token: Token) -> str:
    """El centro de datos de la cuenta: el que anotó el OAuth o el sufijo de la clave de API (`…-us21`).

    Va en el nombre del servidor al que se llama, así que solo pasa lo que tiene esa forma: una clave mal
    pegada no puede llevar el pedido (y el token) a otro servidor.
    """
    found = token.server or token.access_token.rpartition("-")[2]
    if not _DATACENTER.fullmatch(found):
        raise TokenRejected(MAILCHIMP, "El token no dice en qué centro de datos de Mailchimp está la cuenta.")
    return found


def is_id(value: str) -> bool:
    """Si tiene la forma de un id de Mailchimp. Los ids van en la ruta de la URL."""
    return _ID.fullmatch(value) is not None


def api_error(response: HttpResponse) -> OmnisocialError:
    """El error que corresponde a un `problem+json` de Mailchimp."""
    problem = as_dict(response.data)
    title = as_str(problem.get("title"))
    message = as_str(problem.get("detail")) or title or response.summary()
    return ERRORS.error(
        MAILCHIMP, message, status=response.status, code=title, retry_after=response.retry_after()
    )


class MailchimpClient:
    def __init__(self, config: MailchimpConfig, transport: HttpTransport) -> None:
        self._config = config
        self._transport = transport

    @property
    def config(self) -> MailchimpConfig:
        return self._config

    @property
    def transport(self) -> HttpTransport:
        return self._transport

    async def call(self, path: str, token: Token, params: Params | None = None) -> HttpResponse:
        """La respuesta tal cual, para quien necesita mirar el error antes de decidir."""
        base = self._config.api_base.format(dc=datacenter(token))
        return await self._transport.request(
            "GET", f"{base}/{path.lstrip('/')}", params=params, headers=bearer(token.access_token)
        )

    async def get(self, path: str, token: Token, params: Params | None = None) -> dict[str, object]:
        response = await self.call(path, token, params)
        if response.failed:
            raise api_error(response)
        return as_dict(response.data)

    async def pages(
        self, path: str, token: Token, *, key: str, params: Params | None = None
    ) -> AsyncIterator[list[dict[str, object]]]:
        """Recorre un listado de a `page_size`, por desplazamiento. `key` es dónde viene la lista."""
        size = self._config.page_size

        async def fetch(offset: int | None) -> tuple[list[dict[str, object]], int | None]:
            start = offset or 0
            page = await self.get(path, token, {**(params or {}), "count": size, "offset": start})
            items = as_list(page.get(key))
            seen = start + len(items)
            total = as_count(page.get("total_items")) or 0
            return items, seen if items and seen < total else None

        async for items in follow(fetch):
            yield items
