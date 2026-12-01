"""Cliente mínimo de la API v2 de X: autenticación, errores y paginación."""

from __future__ import annotations

from collections.abc import AsyncIterator, Mapping
from datetime import UTC, datetime

from omnisocial.adapters.http.headers import bearer
from omnisocial.adapters.http.paging import follow
from omnisocial.adapters.http.payload import as_dict, as_list, as_str
from omnisocial.adapters.http.transport import HttpResponse, HttpTransport
from omnisocial.adapters.providers.x.config import X, XConfig
from omnisocial.adapters.providers.x.spec import ERRORS
from omnisocial.application.ports import Clock
from omnisocial.domain.errors import OmnisocialError, ProviderError

_TOO_MANY_REQUESTS = 429

Query = Mapping[str, str | int]


def iso(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _problem(body: dict[str, object]) -> tuple[str | None, str | None]:
    """El código y el mensaje de un error. X tiene dos formas: la nueva (`type`, `detail`) y la vieja
    (`errors[0].message`)."""
    kind = as_str(body.get("type")) or ""
    code = kind.rstrip("/").rsplit("/", 1)[-1] if "/problems/" in kind else None
    legacy = as_list(body.get("errors"))
    message = (
        as_str(body.get("detail"))
        or (as_str(legacy[0].get("message")) if legacy else None)
        or as_str(body.get("title"))
    )
    return code, message


class XClient:
    def __init__(self, config: XConfig, transport: HttpTransport, clock: Clock) -> None:
        self._config = config
        self._transport = transport
        self._clock = clock

    @property
    def config(self) -> XConfig:
        return self._config

    @property
    def transport(self) -> HttpTransport:
        return self._transport

    def _url(self, path: str) -> str:
        return f"{self._config.api_base}/{path.lstrip('/')}"

    def error(self, response: HttpResponse) -> OmnisocialError:
        code, message = _problem(as_dict(response.data))
        return ERRORS.error(
            X,
            message or response.summary(),
            status=response.status,
            code=code,
            retry_after=self._retry_after(response),
        )

    def _retry_after(self, response: HttpResponse) -> float | None:
        """X dice cuándo vuelve el límite con una hora (`x-rate-limit-reset`), no con una espera."""
        now = self._clock.now()
        if (
            response.status == _TOO_MANY_REQUESTS
            and (reset := response.seconds_until("x-rate-limit-reset", now)) is not None
        ):
            return reset
        return response.retry_after(now=now)

    def unwrap(self, response: HttpResponse) -> dict[str, object]:
        if response.failed:
            raise self.error(response)
        return as_dict(response.data)

    async def call(
        self,
        method: str,
        path: str,
        token: str,
        *,
        params: Query | None = None,
        json: Mapping[str, object] | None = None,
        read: bool = False,
    ) -> HttpResponse:
        """`read` marca un POST que no publica nada (una parte de un medio, por ejemplo)."""
        return await self._transport.request(
            method,
            self._url(path),
            params=params,
            json=json,
            headers=bearer(token),
            retry_safe="no publica nada en la cuenta" if read else None,
        )

    async def get(self, path: str, token: str, params: Query | None = None) -> dict[str, object]:
        return self.unwrap(await self.call("GET", path, token, params=params))

    async def get_public(self, path: str, params: Query) -> dict[str, object]:
        """Con el token de la app, sin usuario: solo datos públicos."""
        if not self._config.bearer_token:
            raise ProviderError(X, "Hace falta el token de la app de X.")
        return await self.get(path, self._config.bearer_token, params)

    async def pages(self, path: str, token: str, params: Query) -> AsyncIterator[dict[str, object]]:
        """Recorre `meta.next_token`. Devuelve la página entera: los autores vienen aparte, en `includes`."""
        name = "pagination_token" if "search" not in path else "next_token"

        async def fetch(cursor: str | None) -> tuple[dict[str, object], str | None]:
            page = await self.get(path, token, {**params, name: cursor} if cursor else params)
            return page, as_str(as_dict(page.get("meta")).get("next_token"))

        async for page in follow(fetch):
            yield page
