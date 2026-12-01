from __future__ import annotations

from datetime import datetime, timedelta

import httpx
import pytest

from omnisocial.adapters.http.headers import bearer
from omnisocial.adapters.http.httpx_transport import HttpxTransport
from omnisocial.adapters.http.transport import HttpResponse, TransportError
from omnisocial.adapters.system import SystemClock, SystemSecrets, UuidGenerator, uniform_jitter
from tests.fakes import NOW


async def test_transporte_httpx() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.path == "/texto":
            return httpx.Response(200, text="no es json")
        return httpx.Response(201, json={"ok": True})

    transport = HttpxTransport(httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    response = await transport.request("POST", "https://api/x", params={"a": 1}, json={"b": 2})
    assert (response.status, response.data) == (201, {"ok": True})
    assert seen[0].url.params["a"] == "1"
    assert seen[0].content == b'{"b":2}'
    text = await transport.request("GET", "https://api/texto")
    assert (text.data, text.text) == (None, "no es json")
    await transport.aclose()
    await HttpxTransport().aclose()


def test_reloj_ids_y_secretos_de_verdad() -> None:
    assert SystemClock().now().tzinfo is not None
    assert UuidGenerator().new_id() != UuidGenerator().new_id()
    secret = SystemSecrets().token(32)
    assert len(secret) >= 40
    assert "/" not in secret


async def test_transporte_httpx_formulario_cabeceras_y_errores_de_red() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.host == "caido":
            raise httpx.ConnectError("sin ruta")
        return httpx.Response(200, json={}, headers={"Retry-After": "2"})

    transport = HttpxTransport(httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    response = await transport.request(
        "POST", "https://api/token?x=1", form={"code": "c"}, headers={"Authorization": "Bearer t"}
    )
    assert response.header("retry-after") == "2"
    assert seen[0].content == b"code=c"
    assert seen[0].headers["authorization"] == "Bearer t"
    assert seen[0].url.params["x"] == "1"
    with pytest.raises(TransportError, match="caido") as raised:
        await transport.request("GET", "https://caido/x?access_token=secreto")
    assert "secreto" not in str(raised.value)


def test_jitter_de_verdad() -> None:
    assert 0 <= uniform_jitter(2.0) <= 2.0


async def test_transporte_httpx_cuerpo_binario() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(308, headers={"Range": "bytes=0-3"})

    transport = HttpxTransport(httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    response = await transport.request(
        "PUT", "https://subidas/sesion", content=b"\x00\x01\x02\x03", headers={"Content-Range": "bytes 0-3/8"}
    )
    assert (response.status, response.header("range")) == (308, "bytes=0-3")
    assert seen[0].content == b"\x00\x01\x02\x03"
    assert seen[0].headers["content-range"] == "bytes 0-3/8"


@pytest.mark.parametrize(
    ("status", "failed", "rejected"),
    [(200, False, False), (204, False, False), (400, True, True), (499, True, True), (500, True, False)],
)
def test_la_respuesta_dice_si_fallo_y_si_fue_un_rechazo(status: int, *, failed: bool, rejected: bool) -> None:
    """Un 4xx es un rechazo: la red no hizo nada. Un 5xx falló, pero no asegura que no haya hecho nada."""
    response = HttpResponse(status)
    assert (response.failed, response.rejected) == (failed, rejected)


def test_el_resumen_de_un_error_sin_explicacion() -> None:
    assert HttpResponse(502).summary() == "HTTP 502"
    assert HttpResponse(502, text="Bad gateway: /me?access_token=x").status_summary() == "HTTP 502"
    assert HttpResponse(400, text="x" * 500).summary() == "x" * 300


def test_la_cabecera_de_un_token() -> None:
    assert bearer("abc") == {"Authorization": "Bearer abc"}


@pytest.mark.parametrize(
    ("value", "seconds"),
    [
        ("7", 7.0),
        ("1.5", 1.5),
        ("-3", 0.0),
        # `float` acepta todos estos, pero ninguno es una espera.
        ("inf", None),
        ("1e400", None),
        ("nan", None),
        ("Wed, 21 Oct 2026 07:28:00 GMT", None),
        (None, None),
    ],
)
def test_los_segundos_de_una_cabecera(value: str | None, seconds: float | None) -> None:
    response = HttpResponse(429, headers={} if value is None else {"Retry-After": value})
    assert response.retry_after() == seconds


RESPONDED = "Mon, 23 Nov 2026 12:00:00 GMT"
"""La cabecera `Date` de una respuesta dada en `NOW`."""


@pytest.mark.parametrize(
    ("headers", "now", "seconds"),
    [
        # RFC 9110: `Retry-After` también puede ser una fecha. Se cuenta desde la `Date` de la respuesta.
        ({"Retry-After": "Mon, 23 Nov 2026 12:02:00 GMT", "Date": RESPONDED}, None, 120.0),
        # El reloj de la red manda sobre el nuestro, aunque ande corrido.
        (
            {"Retry-After": "Mon, 23 Nov 2026 12:02:00 GMT", "Date": RESPONDED},
            NOW + timedelta(hours=1),
            120.0,
        ),
        # Sin `Date`, desde la hora que pasa quien llama.
        ({"Retry-After": "Mon, 23 Nov 2026 12:00:30 GMT"}, NOW, 30.0),
        # Sin `Date` ni hora propia no se sabe cuánto falta.
        ({"Retry-After": "Mon, 23 Nov 2026 12:00:30 GMT"}, None, None),
        # Una fecha que ya pasó: se puede volver a probar ya.
        ({"Retry-After": "Mon, 23 Nov 2026 11:00:00 GMT", "Date": RESPONDED}, None, 0.0),
        # Una `Date` ilegible no sirve de referencia.
        ({"Retry-After": "Mon, 23 Nov 2026 12:00:30 GMT", "Date": "hoy"}, NOW, 30.0),
        # Los segundos no necesitan referencia.
        ({"Retry-After": "7"}, None, 7.0),
    ],
)
def test_retry_after_como_fecha(headers: dict[str, str], now: datetime | None, seconds: float | None) -> None:
    assert HttpResponse(503, headers=headers).retry_after(now=now) == seconds


@pytest.mark.parametrize(
    ("value", "seconds"),
    [
        (str(int((NOW + timedelta(minutes=5)).timestamp())), 300.0),
        ((NOW + timedelta(minutes=2)).isoformat(), 120.0),
        # Una hora que ya pasó: se puede volver a probar ya.
        (str(int((NOW - timedelta(hours=1)).timestamp())), 0.0),
        # Un número que no cabe en una fecha no es una hora.
        ("9" * 30, None),
        ("pronto", None),
        (None, None),
    ],
)
def test_los_segundos_hasta_la_hora_de_una_cabecera(value: str | None, seconds: float | None) -> None:
    response = HttpResponse(429, headers={} if value is None else {"ratelimit-reset": value})
    assert response.seconds_until("ratelimit-reset", NOW) == seconds
