"""Cliente mínimo de las APIs de Google Business Profile. Son cuatro, cada una en su dominio."""

from __future__ import annotations

from collections.abc import AsyncIterator, Mapping

from omnisocial.adapters.http.headers import bearer
from omnisocial.adapters.http.paging import follow
from omnisocial.adapters.http.payload import as_dict, as_list, as_str
from omnisocial.adapters.http.transport import HttpResponse, HttpTransport, Params
from omnisocial.adapters.providers.google_business.config import GOOGLE_BUSINESS, GoogleBusinessConfig
from omnisocial.adapters.providers.google_business.spec import ERRORS
from omnisocial.domain.errors import OmnisocialError


def _code(error: Mapping[str, object]) -> str | None:
    """El motivo más preciso que la tabla conozca: el de los detalles o, si no, el estado."""
    reasons = [reason for detail in as_list(error.get("details")) if (reason := as_str(detail.get("reason")))]
    known = next((reason for reason in reasons if reason in ERRORS.codes), None)
    return known or as_str(error.get("status")) or (reasons[0] if reasons else None)


def api_error(response: HttpResponse) -> OmnisocialError:
    error = as_dict(as_dict(response.data).get("error"))
    message = as_str(error.get("message")) or response.summary()
    return ERRORS.error(
        GOOGLE_BUSINESS,
        message,
        status=response.status,
        code=_code(error),
        retry_after=response.retry_after(),
    )


def unwrap(response: HttpResponse) -> dict[str, object]:
    if response.failed:
        raise api_error(response)
    return as_dict(response.data)


class GoogleBusinessClient:
    def __init__(self, config: GoogleBusinessConfig, transport: HttpTransport) -> None:
        self._config = config
        self._transport = transport

    @property
    def config(self) -> GoogleBusinessConfig:
        return self._config

    @property
    def transport(self) -> HttpTransport:
        return self._transport

    async def call(
        self,
        method: str,
        url: str,
        token: str,
        *,
        params: Params | None = None,
        json: Mapping[str, object] | None = None,
    ) -> HttpResponse:
        return await self._transport.request(method, url, params=params, json=json, headers=bearer(token))

    async def get(self, url: str, token: str, params: Params | None = None) -> dict[str, object]:
        return unwrap(await self.call("GET", url, token, params=params))

    async def pages(
        self, url: str, token: str, key: str, params: Params | None = None
    ) -> AsyncIterator[dict[str, object]]:
        """Recorre una lista con `pageToken`. Devuelve cada página entera: algunas traen totales además
        de los elementos, que están en `key`."""
        query: dict[str, str | int] = dict(params or {})

        async def fetch(cursor: str | None) -> tuple[dict[str, object], str | None]:
            page = await self.get(url, token, {**query, "pageToken": cursor} if cursor else query)
            return page, as_str(page.get("nextPageToken")) if as_list(page.get(key)) else None

        async for page in follow(fetch, max_pages=self._config.max_pages):
            yield page
