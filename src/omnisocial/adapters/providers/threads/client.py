"""Cliente mínimo de la API de Threads: el token, los errores y la paginación.

Es de Meta y se parece a la Graph API, pero es otra: otro servidor, otra app y otros tokens.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Mapping

from omnisocial.adapters.http.paging import follow
from omnisocial.adapters.http.payload import as_dict, as_id, as_list
from omnisocial.adapters.http.transport import HttpResponse, HttpTransport, Params
from omnisocial.adapters.providers.threads.config import THREADS, ThreadsConfig
from omnisocial.adapters.providers.threads.spec import ERRORS
from omnisocial.domain.errors import OmnisocialError

# Los ids de esta API llegan a veces como número: se leen como texto igual.
as_str = as_id


def api_error(response: HttpResponse) -> OmnisocialError:
    error = as_dict(as_dict(response.data).get("error"))
    # El token va en la URL: el cuerpo de un error que no es de Threads no entra en el mensaje.
    message = as_str(error.get("message")) or response.status_summary()
    return ERRORS.error(
        THREADS,
        message,
        status=response.status,
        code=as_str(error.get("code")),
        retry_after=response.retry_after(),
    )


def unwrap(response: HttpResponse) -> dict[str, object]:
    body = as_dict(response.data)
    if response.failed or "error" in body:
        raise api_error(response)
    return body


class ThreadsClient:
    def __init__(self, config: ThreadsConfig, transport: HttpTransport) -> None:
        self._config = config
        self._transport = transport

    @property
    def config(self) -> ThreadsConfig:
        return self._config

    @property
    def transport(self) -> HttpTransport:
        return self._transport

    def _url(self, path: str) -> str:
        return f"{self._config.base}/{path.lstrip('/')}"

    async def get(self, path: str, token: str, params: Params | None = None) -> dict[str, object]:
        response = await self._transport.request(
            "GET", self._url(path), params={**(params or {}), "access_token": token}
        )
        return unwrap(response)

    async def post(self, path: str, token: str, fields: Mapping[str, str]) -> HttpResponse:
        """La respuesta tal cual, para quien necesita distinguir un rechazo de una falla. Los datos van
        en el cuerpo: un texto con links no entra bien en una URL."""
        return await self._transport.request("POST", self._url(path), form={**fields, "access_token": token})

    async def delete(self, path: str, token: str) -> dict[str, object]:
        response = await self._transport.request("DELETE", self._url(path), params={"access_token": token})
        return unwrap(response)

    async def pages(self, path: str, token: str, params: Params) -> AsyncIterator[list[dict[str, object]]]:
        """Recorre `paging.cursors.after`. Quien llama decide cuándo cortar."""

        async def fetch(cursor: str | None) -> tuple[list[dict[str, object]], str | None]:
            page = await self.get(path, token, {**params, "after": cursor} if cursor else params)
            items = as_list(page.get("data"))
            after = as_str(as_dict(as_dict(page.get("paging")).get("cursors")).get("after"))
            return items, after if page.get("data") else None

        async for items in follow(fetch):
            yield items
