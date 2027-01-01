"""La traducción de cada capacidad de Mailchimp, con respuestas de la forma de su especificación."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from omnisocial import (
    Asset,
    Period,
    PermissionMissing,
    ProviderError,
    TimeWindow,
    Token,
    TokenKind,
    TokenRejected,
)
from omnisocial.adapters.providers.mailchimp.client import MailchimpClient, datacenter
from omnisocial.adapters.providers.mailchimp.oauth import MailchimpOAuth
from omnisocial.mailchimp import (
    DOMAINS,
    LINKS,
    LOCATIONS,
    MAILCHIMP,
    MAILCHIMP_AUDIENCE,
    MEMBER_COUNT,
    SPEC,
    TIMESERIES,
    MailchimpConfig,
    mailchimp_provider,
)
from omnisocial.network import Capability, HttpResponse, Provider
from omnisocial.testing import FakeTransport
from tests.adapters.mailchimp import samples
from tests.adapters.mailchimp.samples import AUDIENCE, BASE, METADATA_URL, TOKEN_URL, problem, report
from tests.fakes import NOW, FakeClock

TOKEN = Token(TokenKind.USER, "acceso-1", server="us21")
KEY = Token(TokenKind.SYSTEM, "0123456789abcdef-us21")
AUDIENCE_ASSET = Asset("activo-1", "conexion-1", MAILCHIMP, "dueño", MAILCHIMP_AUDIENCE, AUDIENCE)
CAMPAIGN = "c0000000a2"


def build(transport: FakeTransport, **config: object) -> Provider:
    settings = MailchimpConfig(client_id="app", client_secret="secreto", **config)  # type: ignore[arg-type]  # valores sueltos: mypy no ve el tipo de cada uno
    return mailchimp_provider(settings, transport, clock=FakeClock())


@pytest.fixture
def transport() -> FakeTransport:
    return FakeTransport(base=BASE)


# ── Conectar ────────────────────────────────────────────────────────────────────────────────────


async def test_el_canje_anota_el_centro_de_datos_y_el_token_no_vence(transport: FakeTransport) -> None:
    transport.on("POST", TOKEN_URL, {"access_token": "acceso-1", "expires_in": 0, "scope": None})
    transport.on("GET", METADATA_URL, samples.METADATA)
    oauth = build(transport).require_oauth()
    token = await oauth.exchange_code(
        code="codigo", redirect_uri="https://api.ejemplo.com/cb", code_verifier=None
    )
    assert (token.server, token.expires_at, token.refresh_token) == ("us21", None, None)
    assert not oauth.can_refresh(token)
    assert transport.calls[1].headers == {"Authorization": "OAuth acceso-1"}
    url = oauth.authorization_url(state="s", redirect_uri="r", scopes=(), code_challenge="d")
    assert url.startswith("https://login.mailchimp.com/oauth2/authorize?")
    assert "scope" not in url
    assert "code_challenge" not in url


@pytest.mark.parametrize(
    ("metadata", "error"),
    [
        (problem(401, "API Key Invalid"), TokenRejected),
        (HttpResponse(200, {"role": "owner"}, ""), ProviderError),
    ],
)
async def test_sin_centro_de_datos_no_hay_token(
    transport: FakeTransport, metadata: HttpResponse, error: type[Exception]
) -> None:
    transport.on("POST", TOKEN_URL, {"access_token": "acceso-1"})
    transport.on("GET", METADATA_URL, metadata)
    with pytest.raises(error):
        await build(transport).require_oauth().exchange_code(code="c", redirect_uri="r", code_verifier=None)


def test_sin_app_no_hay_dialogo_pero_si_todo_lo_demas(transport: FakeTransport) -> None:
    provider = mailchimp_provider(MailchimpConfig(), transport)
    assert provider.oauth is None
    assert provider.capabilities == SPEC.capabilities - {Capability.LOGIN}
    with pytest.raises(ValueError, match="client_id"):
        MailchimpOAuth(MailchimpClient(MailchimpConfig(), transport), FakeClock())


async def test_una_clave_de_api_dice_su_centro_de_datos(transport: FakeTransport) -> None:
    transport.on("GET", "", samples.ACCOUNT)
    identity = await build(transport).require_identity().identity(KEY)
    assert (identity.external_id, identity.name, identity.email) == (
        "8d3a3db4d97663a9074efcc16",
        "Marca",
        "equipo@ejemplo.com",
    )
    assert transport.calls[0].headers == {"Authorization": "Bearer 0123456789abcdef-us21"}


@pytest.mark.parametrize("pegado", ["sin-guion-final", "clave-evil.com/x", "clave", "clave-us21.evil.com"])
async def test_una_clave_sin_centro_de_datos_no_llega_a_ningun_servidor(
    transport: FakeTransport, pegado: str
) -> None:
    with pytest.raises(TokenRejected) as rejected:
        await build(transport).require_identity().identity(Token(TokenKind.SYSTEM, pegado))
    assert pegado not in str(rejected.value)
    assert not transport.calls


def test_el_centro_de_datos_del_oauth_manda_sobre_el_sufijo() -> None:
    assert datacenter(Token(TokenKind.USER, "acceso-us1", server="us21")) == "us21"


async def test_una_cuenta_sin_id_no_se_guarda(transport: FakeTransport) -> None:
    transport.on("GET", "", {"account_name": "Marca"})
    with pytest.raises(ProviderError, match="id de la cuenta"):
        await build(transport).require_identity().identity(TOKEN)


# ── Audiencias ──────────────────────────────────────────────────────────────────────────────────


async def test_las_audiencias_se_recorren_por_paginas(transport: FakeTransport) -> None:
    transport.on(
        "GET",
        "lists",
        {"lists": [{"id": "a1", "name": "Uno"}, {"id": "a2", "name": "Dos"}], "total_items": 3},
        {"lists": [{"id": "a3", "name": "Tres"}], "total_items": 3},
    )
    found = await build(transport, page_size=2).require_assets().discover(TOKEN)
    assert [(a.kind, a.external_id, a.name) for a in found] == [
        (MAILCHIMP_AUDIENCE, "a1", "Uno"),
        (MAILCHIMP_AUDIENCE, "a2", "Dos"),
        (MAILCHIMP_AUDIENCE, "a3", "Tres"),
    ]
    assert [call.params["offset"] for call in transport.calls] == [0, 2]


# ── Envíos ──────────────────────────────────────────────────────────────────────────────────────


async def test_los_envios_de_la_audiencia_con_sus_numeros(transport: FakeTransport) -> None:
    transport.on("GET", "reports", samples.REPORTS)
    window = TimeWindow(datetime(2026, 11, 1, tzinfo=UTC), datetime(2026, 11, 30, tzinfo=UTC))
    posts = (
        await build(transport).require_content().list_posts(AUDIENCE_ASSET, TOKEN, window=window, limit=None)
    )
    # Solo los de esta audiencia, del más nuevo al más viejo.
    assert [post.external_id for post in posts] == ["c0000000a2", "c0000000a1"]
    newest = posts[0]
    assert newest.text == "Lo nuevo de este mes"
    assert newest.created_at == datetime(2026, 11, 20, 13, tzinfo=UTC)
    assert (newest.media_type, newest.view_count, newest.share_count) == ("regular", 410, 2)
    assert (newest.like_count, newest.comment_count, newest.permalink) == (None, None, None)
    assert newest.metrics["emails_sent"] == 1000
    assert newest.metrics["open_rate"] == 0.414
    assert newest.metrics["unique_subscriber_clicks"] == 61
    assert newest.metrics["hard_bounces"] == 3
    assert newest.metrics["list_open_rate"] == 38.2
    assert newest.metrics["industry_click_rate"] == 0.04
    # Lo que el reporte no trae no aparece en cero.
    assert "industry_unsub_rate" not in newest.metrics
    assert transport.calls[0].params == {
        "since_send_time": "2026-11-01T00:00:00+00:00",
        "before_send_time": "2026-11-30T00:00:00+00:00",
        "count": 200,
        "offset": 0,
    }


async def test_los_envios_sin_ventana_y_con_tope(transport: FakeTransport) -> None:
    sin_fecha = {**report("c0000000a3"), "send_time": None, "subject_line": None}
    transport.on("GET", "reports", {"reports": [sin_fecha, *samples.REPORT_LIST], "total_items": 5})
    content = build(transport).require_content()
    posts = await content.list_posts(AUDIENCE_ASSET, TOKEN, window=TimeWindow(), limit=1)
    assert [post.external_id for post in posts] == ["c0000000a2"]
    assert transport.calls[0].params == {"count": 200, "offset": 0}
    todos = await content.list_posts(AUDIENCE_ASSET, TOKEN, window=TimeWindow(), limit=None)
    # Un envío sin fecha va al final, y sin asunto se muestra su título interno.
    assert (todos[-1].external_id, todos[-1].text) == ("c0000000a3", "Novedades de noviembre")


# ── Métricas de la audiencia ────────────────────────────────────────────────────────────────────


async def test_los_suscriptores_y_la_actividad_diaria(transport: FakeTransport) -> None:
    transport.on("GET", f"lists/{AUDIENCE}", {"stats": {"member_count": 1200}})
    transport.on("GET", f"lists/{AUDIENCE}/activity", samples.ACTIVITY)
    insights = build(transport).require_insights()
    window = TimeWindow(datetime(2026, 11, 30, tzinfo=UTC), None)
    series = await insights.read(
        AUDIENCE_ASSET,
        TOKEN,
        metrics=[MEMBER_COUNT, "subs", "unsubs", "inventada"],
        period=Period.DAY,
        window=window,
    )
    assert [(s.name, s.period) for s in series] == [
        (MEMBER_COUNT, Period.LIFETIME),
        ("subs", Period.DAY),
        ("unsubs", Period.DAY),
    ]
    assert [(p.end_time, p.value) for p in series[0].points] == [(NOW, 1200.0)]
    # Solo el día que entra en la ventana.
    assert [p.value for p in series[1].points] == [9.0]
    todo = await insights.read(
        AUDIENCE_ASSET, TOKEN, metrics=["subs"], period=Period.DAY, window=TimeWindow()
    )
    # Del día más viejo al más nuevo, sin las filas que no dicen de qué día son.
    assert [p.value for p in todo[0].points] == [3.0, 9.0]
    assert transport.calls[1].params == {"count": 180}
    assert insights.api_version == "3.0"


async def test_sin_metricas_conocidas_no_se_llama(transport: FakeTransport) -> None:
    transport.on("GET", f"lists/{AUDIENCE}", {"stats": {}})
    insights = build(transport).require_insights()
    assert (
        await insights.read(AUDIENCE_ASSET, TOKEN, metrics=["x"], period=Period.DAY, window=TimeWindow())
        == []
    )
    assert not transport.calls
    assert (
        await insights.read(
            AUDIENCE_ASSET, TOKEN, metrics=[MEMBER_COUNT], period=Period.DAY, window=TimeWindow()
        )
        == []
    )


# ── El detalle de un envío ──────────────────────────────────────────────────────────────────────


def _script_detail(transport: FakeTransport, campaign: object = samples.CAMPAIGN) -> None:
    transport.on("GET", f"reports/{CAMPAIGN}", report(CAMPAIGN))
    transport.on("GET", f"reports/{CAMPAIGN}/click-details", samples.CLICKS)
    transport.on("GET", f"reports/{CAMPAIGN}/domain-performance", samples.DOMAINS)
    transport.on("GET", f"reports/{CAMPAIGN}/locations", samples.LOCATIONS)
    transport.on("GET", f"campaigns/{CAMPAIGN}", campaign)


async def test_el_detalle_de_un_envio(transport: FakeTransport) -> None:
    _script_detail(transport)
    detail = await build(transport).require_post_insights().read_post(AUDIENCE_ASSET, TOKEN, post_id=CAMPAIGN)
    assert detail is not None
    assert detail.post.permalink == "https://mailchi.mp/marca/novedades"
    assert detail.post.metrics["unique_opens"] == 410
    assert [b.name for b in detail.breakdowns] == [LINKS, DOMAINS, LOCATIONS, TIMESERIES]
    links = detail.breakdown(LINKS)
    assert links is not None
    assert [(row.label, row.values["total_clicks"]) for row in links.rows] == [
        ("https://ejemplo.com/nota", 60.0),
        ("https://ejemplo.com/tienda", 30.0),
    ]
    assert "click_percentage" not in links.rows[1].values
    domains = detail.breakdown(DOMAINS)
    assert domains is not None
    assert domains.rows[1].values == {"emails_sent": 200.0, "opens": 80.0, "opens_pct": 0.4}
    places = detail.breakdown(LOCATIONS)
    assert places is not None
    assert [(row.label, dict(row.values)) for row in places.rows] == [
        ("AR-B", {"opens": 300.0}),
        ("UY", {"opens": 40.0}),
    ]
    hours = detail.breakdown(TIMESERIES)
    assert hours is not None
    assert [row.label for row in hours.rows] == ["2026-11-20T13:00:00+00:00", "2026-11-20T14:00:00+00:00"]
    clicks = next(call for call in transport.calls if call.path.endswith("click-details"))
    assert clicks.params == {"count": 100, "sort_field": "total_clicks", "sort_dir": "DESC"}


async def test_un_email_de_automatizacion_queda_sin_link(transport: FakeTransport) -> None:
    _script_detail(transport, problem(404, "Resource Not Found"))
    detail = await build(transport).require_post_insights().read_post(AUDIENCE_ASSET, TOKEN, post_id=CAMPAIGN)
    assert detail is not None
    assert detail.post.permalink is None


@pytest.mark.parametrize(
    "found",
    [
        problem(404, "Resource Not Found"),
        HttpResponse(200, report(CAMPAIGN, audience=samples.OTHER_AUDIENCE), ""),
    ],
)
async def test_un_envio_que_no_existe_o_es_de_otra_audiencia(
    transport: FakeTransport, found: HttpResponse
) -> None:
    transport.on("GET", f"reports/{CAMPAIGN}", found)
    reader = build(transport).require_post_insights()
    assert await reader.read_post(AUDIENCE_ASSET, TOKEN, post_id=CAMPAIGN) is None
    assert len(transport.calls) == 1


async def test_un_id_con_otra_forma_no_llega_a_la_red(transport: FakeTransport) -> None:
    reader = build(transport).require_post_insights()
    assert await reader.read_post(AUDIENCE_ASSET, TOKEN, post_id="../lists") is None
    assert not transport.calls


async def test_un_reporte_sin_id_no_es_un_envio(transport: FakeTransport) -> None:
    _script_detail(transport)
    transport.routes["GET", f"reports/{CAMPAIGN}"] = [HttpResponse(200, {"list_id": AUDIENCE}, "")]
    reader = build(transport).require_post_insights()
    assert await reader.read_post(AUDIENCE_ASSET, TOKEN, post_id=CAMPAIGN) is None


# ── Errores ─────────────────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("response", "error", "match"),
    [
        (problem(401, "API Key Invalid", "Your API key may be invalid"), TokenRejected, "may be invalid"),
        # Un 401 con otro título, o sin cuerpo, también es una clave que no vale.
        (HttpResponse(401, None, "Unauthorized"), TokenRejected, "Unauthorized"),
        (problem(403, "Wrong Datacenter"), TokenRejected, "no"),
        (problem(403, "Forbidden", "Not permitted"), PermissionMissing, "Not permitted"),
        (HttpResponse(500, {"title": "Internal Server Error"}, ""), ProviderError, "Internal Server Error"),
    ],
)
async def test_cada_error_dice_que_paso(
    transport: FakeTransport, response: HttpResponse, error: type[Exception], match: str
) -> None:
    transport.on("GET", f"reports/{CAMPAIGN}", response)
    with pytest.raises(error, match=match):
        await build(transport).require_post_insights().read_post(AUDIENCE_ASSET, TOKEN, post_id=CAMPAIGN)
