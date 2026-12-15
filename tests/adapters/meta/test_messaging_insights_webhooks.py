from __future__ import annotations

import hashlib
import hmac
import json
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

import pytest
from omniwebhook import IncomingRequest, Verified

from omnisocial.adapters.providers.meta.catalog import DEFAULT_CATALOG
from omnisocial.adapters.providers.meta.config import FACEBOOK_PAGE, INSTAGRAM_ACCOUNT, META
from omnisocial.adapters.providers.meta.graph import GraphClient
from omnisocial.adapters.providers.meta.insights import MetaInsightsReader
from omnisocial.adapters.providers.meta.messaging import MetaMessagingGateway
from omnisocial.adapters.providers.meta.provider import meta_webhooks
from omnisocial.adapters.providers.meta.webhooks import (
    MESSAGE_FIELDS,
    MetaWebhookParser,
    verify_subscription,
)
from omnisocial.domain.asset import Asset
from omnisocial.domain.errors import ProviderError
from omnisocial.domain.inbox import InboxKind, from_event
from omnisocial.domain.messaging import AttachmentKind, DeliveryStatus, OutboundMessage
from omnisocial.domain.metrics import CanonicalMetric, MetricPoint, Period
from omnisocial.domain.token import Token, TokenKind
from omnisocial.domain.webhooks import EventAction, EventKind, SocialEvent
from omnisocial.domain.window import TimeWindow
from tests.adapters.meta.conftest import FakeGraph, config
from tests.fakes import NOW, FakeClock

TOKEN = Token(TokenKind.ASSET, "tok")
PAGE = Asset("a1", "c1", META, "dueño", FACEBOOK_PAGE, "p1")
INSTAGRAM = Asset("a2", "c1", META, "dueño", INSTAGRAM_ACCOUNT, "ig1", parent_external_id="p1")
ORPHAN = Asset("a3", "c1", META, "dueño", INSTAGRAM_ACCOUNT, "ig2")


# ── Mensajes ────────────────────────────────────────────────────────────────────────────────────


async def test_conversaciones_de_messenger_e_instagram(fake: FakeGraph, graph: GraphClient) -> None:
    fake.on(
        "GET",
        "p1/conversations",
        {
            "data": [
                {
                    "id": "t1",
                    "updated_time": "2026-11-20T10:00:00+0000",
                    "participants": {"data": [{"id": "u1"}, {"id": "p1"}]},
                },
                {"updated_time": "sin id"},
            ]
        },
    )
    gateway = MetaMessagingGateway(graph)
    [conversation] = await gateway.list_conversations(PAGE, TOKEN, limit=10)
    assert (conversation.participant_ids, conversation.channel) == (("u1", "p1"), "messenger")
    [ig] = await gateway.list_conversations(INSTAGRAM, TOKEN, limit=None)
    assert ig.channel == "instagram"
    assert ig.asset_external_id == "ig1"
    assert [c.params["platform"] for c in fake.calls] == ["messenger", "instagram"]


async def test_mensajes_distinguen_lo_que_mando_el_activo(fake: FakeGraph, graph: GraphClient) -> None:
    fake.on(
        "GET",
        "t1/messages",
        {
            "data": [
                {
                    "id": "m2",
                    "message": "Hola, ¿en qué te ayudo?",
                    "from": {"id": "ig1"},
                    "created_time": "2026-11-20T10:05:00+0000",
                },
                {
                    "id": "m1",
                    "message": "Hola",
                    "from": {"id": "u1"},
                    "created_time": "2026-11-20T10:00:00+0000",
                },
                {"message": "sin id"},
            ]
        },
    )
    reply, inbound = await MetaMessagingGateway(graph).list_messages(
        INSTAGRAM, TOKEN, conversation_id="t1", limit=None
    )
    assert reply.from_asset
    assert not inbound.from_asset
    assert inbound.sender_id == "u1"


async def test_enviar_por_la_pagina(fake: FakeGraph, graph: GraphClient) -> None:
    fake.on("POST", "p1/messages", {"recipient_id": "u1", "message_id": "mid.1"})
    gateway = MetaMessagingGateway(graph)
    assert await gateway.send(INSTAGRAM, TOKEN, recipient_id="u1", message=OutboundMessage("Hola")) == "mid.1"
    assert fake.calls[0].json == {
        "recipient": {"id": "u1"},
        "message": {"text": "Hola"},
        "messaging_type": "RESPONSE",
    }
    assert gateway.reply_window.duration == timedelta(hours=24)


async def test_enviar_sin_id_o_sin_pagina_es_error(fake: FakeGraph, graph: GraphClient) -> None:
    fake.on("POST", "p1/messages", {"recipient_id": "u1"})
    gateway = MetaMessagingGateway(graph)
    with pytest.raises(ProviderError, match="id del mensaje"):
        await gateway.send(PAGE, TOKEN, recipient_id="u1", message=OutboundMessage("Hola"))
    with pytest.raises(ProviderError, match="página conectada"):
        await gateway.list_conversations(ORPHAN, TOKEN, limit=None)


# ── Métricas ────────────────────────────────────────────────────────────────────────────────────


@pytest.fixture
def reader(graph: GraphClient) -> MetaInsightsReader:
    return MetaInsightsReader(graph, FakeClock())


async def test_metricas_de_pagina_parten_la_ventana(fake: FakeGraph, reader: MetaInsightsReader) -> None:
    fake.on(
        "GET",
        "p1/insights",
        {
            "data": [
                {
                    "name": "page_follows",
                    "values": [
                        {"value": 100, "end_time": "2026-08-02T07:00:00+0000"},
                        {"value": {"AR": 3, "ES": 2}, "end_time": "2026-08-03T07:00:00+0000"},
                        {"value": "raro", "end_time": "2026-08-04T07:00:00+0000"},
                    ],
                },
                {"values": []},
            ]
        },
    )
    window = TimeWindow(NOW - timedelta(days=120), NOW)
    [series] = await reader.read(PAGE, TOKEN, metrics=["page_follows"], period=Period.DAY, window=window)
    assert len(fake.calls) == 2  # 90 + 30 días
    assert series.points[:2] == (
        MetricPoint(datetime(2026, 8, 2, 7, tzinfo=UTC), 100.0),
        MetricPoint(datetime(2026, 8, 3, 7, tzinfo=UTC), 5.0),
    )
    first = fake.calls[0].params
    assert (first["metric"], first["period"]) == ("page_follows", "day")
    assert first["until"] - first["since"] == 90 * 86400  # type: ignore[operator]


async def test_sin_ventana_usa_los_ultimos_28_dias(fake: FakeGraph, reader: MetaInsightsReader) -> None:
    fake.on("GET", "p1/insights", {"data": []})
    assert (
        await reader.read(PAGE, TOKEN, metrics=["page_follows"], period=Period.DAY, window=TimeWindow()) == []
    )
    params = fake.calls[0].params
    assert params["until"] == int(NOW.timestamp())
    assert params["since"] == int((NOW - timedelta(days=28)).timestamp())


async def test_instagram_separa_series_y_totales(fake: FakeGraph, reader: MetaInsightsReader) -> None:
    fake.on(
        "GET",
        "ig1/insights",
        {"data": [{"name": "reach", "values": [{"value": 10, "end_time": "2026-11-22T08:00:00+0000"}]}]},
        {"data": [{"name": "views", "total_value": {"value": 500}}, {"name": "likes", "total_value": {}}]},
    )
    window = TimeWindow(NOW - timedelta(days=7), NOW)
    series = await reader.read(
        INSTAGRAM, TOKEN, metrics=["reach", "views", "likes"], period=Period.DAYS_28, window=window
    )
    assert [(s.name, s.points) for s in series] == [
        ("reach", (MetricPoint(datetime(2026, 11, 22, 8, tzinfo=UTC), 10.0),)),
        ("views", (MetricPoint(NOW, 500.0),)),
    ]
    assert "metric_type" not in fake.calls[0].params
    assert fake.calls[1].params["metric_type"] == "total_value"
    assert fake.calls[1].params["metric"] == "views,likes"
    assert reader.api_version == "v24.0"


async def test_instagram_pide_los_totales_diarios_de_a_un_dia(
    fake: FakeGraph, reader: MetaInsightsReader
) -> None:
    fake.on(
        "GET",
        "ig1/insights",
        {"data": [{"name": "views", "total_value": {"value": 100}}, {"name": "likes", "total_value": {}}]},
        {
            "data": [
                {"name": "views", "total_value": {"value": 120}},
                {"name": "likes", "total_value": {"value": 4}},
            ]
        },
    )
    # Del 20 a las 00:00 al 22 a las 00:00 del Pacífico: dos días enteros.
    window = TimeWindow(datetime(2026, 11, 20, 8, tzinfo=UTC), datetime(2026, 11, 22, 8, tzinfo=UTC))
    series = await reader.read(INSTAGRAM, TOKEN, metrics=["views", "likes"], period=Period.DAY, window=window)
    end_20, end_21 = datetime(2026, 11, 21, 8, tzinfo=UTC), datetime(2026, 11, 22, 8, tzinfo=UTC)
    assert [(s.name, s.points) for s in series] == [
        ("views", (MetricPoint(end_20, 100.0), MetricPoint(end_21, 120.0))),
        ("likes", (MetricPoint(end_21, 4.0),)),
    ]
    assert [(c.params["since"], c.params["until"]) for c in fake.calls] == [
        (int(window.since.timestamp()), int(end_20.timestamp())),  # type: ignore[union-attr]
        (int(end_20.timestamp()), int(end_21.timestamp())),
    ]
    assert all(c.params["metric"] == "views,likes" for c in fake.calls)
    assert all(c.params["metric_type"] == "total_value" for c in fake.calls)


async def test_un_dia_que_empieza_a_mitad_se_pide_entero(fake: FakeGraph, reader: MetaInsightsReader) -> None:
    fake.on("GET", "ig1/insights", {"data": []})
    # NOW es el 23 a las 12:00 UTC, las 04:00 del Pacífico: se pide el 23 completo.
    await reader.read(
        INSTAGRAM,
        TOKEN,
        metrics=["views"],
        period=Period.DAY,
        window=TimeWindow(NOW, NOW + timedelta(hours=1)),
    )
    [call] = fake.calls
    assert call.params["since"] == int(datetime(2026, 11, 23, 8, tzinfo=UTC).timestamp())
    assert call.params["until"] == int(datetime(2026, 11, 24, 8, tzinfo=UTC).timestamp())


def test_el_catalogo_de_paginas_usa_las_metricas_vigentes() -> None:
    def native(metric: CanonicalMetric) -> str | None:
        return DEFAULT_CATALOG.native_for(FACEBOOK_PAGE, metric, "v26.0")

    assert native(CanonicalMetric.REACH) == "page_total_media_view_unique"
    assert native(CanonicalMetric.IMPRESSIONS) == native(CanonicalMetric.VIEWS) == "page_media_view"
    assert DEFAULT_CATALOG.canonical_for(FACEBOOK_PAGE, "page_media_view", "v26.0") is CanonicalMetric.VIEWS
    retired = {"page_impressions", "page_impressions_unique", "page_views_total"}
    assert not retired & {entry.native for entry in DEFAULT_CATALOG.entries}


async def test_meta_cierra_los_dias_en_el_pacifico(fake: FakeGraph, reader: MetaInsightsReader) -> None:
    assert datetime(2026, 11, 23, 8, tzinfo=UTC).astimezone(reader.day_zone).hour == 0
    assert await reader.read(PAGE, TOKEN, metrics=[], period=Period.DAY, window=TimeWindow()) == []
    assert fake.calls == []


# ── Webhooks ────────────────────────────────────────────────────────────────────────────────────


def _signed(body: bytes, secret: bytes = b"secreto") -> dict[str, str]:
    return {"x-hub-signature-256": "sha256=" + hmac.new(secret, body, hashlib.sha256).hexdigest()}


def test_suscripcion() -> None:
    query = {"hub.mode": "subscribe", "hub.verify_token": "verificar", "hub.challenge": "123"}
    assert verify_subscription(query, "verificar") == "123"
    assert verify_subscription({**query, "hub.verify_token": "otro"}, "verificar") is None
    assert verify_subscription({**query, "hub.mode": "otra"}, "verificar") is None
    assert verify_subscription(query, None) is None


def _verify(parser: MetaWebhookParser, body: bytes, headers: dict[str, str]) -> str:
    verification = parser.verifier.verify(IncomingRequest(headers=list(headers.items()), query=[], body=body))
    return "ok" if isinstance(verification, Verified) else verification.outcome


def test_firma() -> None:
    parser = MetaWebhookParser(config())
    body = b'{"object":"page"}'
    assert _verify(parser, body, _signed(body)) == "ok"
    assert _verify(parser, body, {"X-Hub-Signature-256": _signed(body)["x-hub-signature-256"]}) == "ok"
    assert _verify(parser, body, _signed(body, b"otro")) == "invalid"
    assert _verify(parser, body + b" ", _signed(body)) == "invalid"
    assert _verify(parser, body, {}) == "missing"
    assert _verify(parser, body, {"x-hub-signature-256": "sha1=abc"}) == "malformed"


def test_rotacion_del_secreto() -> None:
    body = b'{"object":"page"}'
    rotating = MetaWebhookParser(config(app_secret="nuevo", previous_app_secrets=("secreto",)))
    assert _verify(rotating, body, _signed(body, b"secreto")) == "ok"
    assert _verify(rotating, body, _signed(body, b"nuevo")) == "ok"
    assert (
        _verify(MetaWebhookParser(config(app_secret="nuevo")), body, _signed(body, b"secreto")) == "invalid"
    )


def test_los_secretos_no_aparecen_en_repr() -> None:
    assert "anterior" not in repr(config(previous_app_secrets=("anterior",)))


def test_traduce_avisos_de_pagina_instagram_y_mensajes() -> None:
    payload = {
        "object": "page",
        "entry": [
            {
                "id": "p1",
                "time": 1795000000,
                "changes": [
                    {
                        "field": "feed",
                        "value": {
                            "item": "comment",
                            "verb": "add",
                            "comment_id": "c1",
                            "message": "Hola",
                            "from": {"id": "u1"},
                            "created_time": 1795000001,
                        },
                    },
                    {"field": "feed", "value": {"item": "status", "verb": "edited", "post_id": "p1_9"}},
                    {"field": "feed", "value": {"item": "reaction", "verb": "remove"}},
                    {"field": "comments", "value": {"id": "c2", "text": "Lindo", "from": {"id": "u2"}}},
                    {"field": "mentions", "value": {"media_id": "m1"}},
                    {"field": "ratings", "value": {}},
                ],
                "messaging": [
                    {
                        "sender": {"id": "u3"},
                        "timestamp": 1795000002000,
                        "message": {"mid": "mid.1", "text": "Hola"},
                    },
                    {"sender": {"id": "u3"}, "message": {"mid": "mid.2", "is_deleted": True}},
                    {"sender": {"id": "u3"}, "read": {"watermark": 1}},
                ],
            },
            {"changes": []},
        ],
    }
    events = MetaWebhookParser(config()).parse(json.dumps(payload).encode())
    assert [(e.kind, e.action, e.object_external_id) for e in events] == [
        (EventKind.COMMENT, EventAction.CREATED, "c1"),
        (EventKind.POST, EventAction.UPDATED, "p1_9"),
        (EventKind.OTHER, EventAction.UNKNOWN, None),
        (EventKind.COMMENT, EventAction.CREATED, "c2"),
        (EventKind.MENTION, EventAction.CREATED, "m1"),
        (EventKind.OTHER, EventAction.UNKNOWN, None),
        (EventKind.MESSAGE, EventAction.CREATED, "mid.1"),
        (EventKind.MESSAGE, EventAction.DELETED, "mid.2"),
        (EventKind.MESSAGE, EventAction.UPDATED, None),
    ]
    comment = events[0]
    assert (comment.asset_external_id, comment.actor_id, comment.text) == ("p1", "u1", "Hola")
    assert comment.occurred_at == datetime.fromtimestamp(1795000001, UTC)
    assert events[2].occurred_at == datetime.fromtimestamp(1795000000, UTC)
    assert events[6].occurred_at == datetime.fromtimestamp(1795000002, UTC)


def test_un_cuerpo_que_no_es_json_no_produce_eventos() -> None:
    assert MetaWebhookParser(config()).parse(b"<html>") == []


def test_un_aviso_con_json_demasiado_anidado_no_trae_eventos() -> None:
    assert MetaWebhookParser(config()).parse(b"[" * 100_000) == []


def _events(
    *, changes: list[dict[str, object]] | None = None, messaging: list[dict[str, object]] | None = None
) -> Sequence[SocialEvent]:
    entry = {"id": "p1", "time": 1795000000, "changes": changes or [], "messaging": messaging or []}
    return MetaWebhookParser(config()).parse(json.dumps({"entry": [entry]}).encode())


def test_un_comentario_de_pagina_trae_su_hilo_y_quien_lo_escribio() -> None:
    first, reply, own, hidden = _events(
        changes=[
            {
                "field": "feed",
                "value": {
                    "item": "comment",
                    "verb": "add",
                    "comment_id": "p1_9_c1",
                    "post_id": "p1_9",
                    "parent_id": "p1_9",
                    "message": "Hola",
                    "from": {"id": "u1", "name": "Ana"},
                },
            },
            {
                "field": "feed",
                "value": {
                    "item": "comment",
                    "verb": "add",
                    "comment_id": "p1_9_c2",
                    "post_id": "p1_9",
                    "parent_id": "p1_9_c1",
                    "from": {"id": "u2", "name": "Beto"},
                },
            },
            {
                "field": "feed",
                "value": {
                    "item": "comment",
                    "verb": "add",
                    "comment_id": "p1_9_c3",
                    "post_id": "p1_9",
                    "parent_id": "p1_9_c1",
                    "from": {"id": "p1", "name": "La página"},
                },
            },
            {"field": "feed", "value": {"item": "comment", "verb": "hide", "comment_id": "p1_9_c1"}},
        ]
    )
    assert (first.actor_name, first.post_external_id, first.conversation_external_id, first.from_asset) == (
        "Ana",
        "p1_9",
        "p1_9",
        False,
    )
    assert (reply.post_external_id, reply.conversation_external_id) == ("p1_9", "p1_9_c1")
    assert own.from_asset is True
    assert hidden.action is EventAction.UPDATED
    item = from_event(reply)
    assert item is not None
    assert (item.kind, item.thread_external_id, item.post_external_id, item.from_asset) == (
        InboxKind.COMMENT,
        "p1_9_c1",
        "p1_9",
        False,
    )
    own_item = from_event(own)
    assert own_item is not None
    assert own_item.from_asset is True


def test_un_comentario_de_instagram_trae_la_publicacion_y_el_usuario() -> None:
    first, reply = _events(
        changes=[
            {
                "field": "comments",
                "value": {
                    "id": "c1",
                    "text": "Lindo",
                    "from": {"id": "u1", "username": "ana"},
                    "media": {"id": "m1"},
                },
            },
            {
                "field": "comments",
                "value": {
                    "id": "c2",
                    "text": "Sí",
                    "from": {"id": "u2"},
                    "media": {"id": "m1"},
                    "parent_id": "c1",
                },
            },
        ]
    )
    assert (first.actor_name, first.post_external_id, first.conversation_external_id) == ("ana", "m1", "m1")
    assert (reply.actor_name, reply.post_external_id, reply.conversation_external_id) == (None, "m1", "c1")


def test_las_menciones_de_instagram_y_de_pagina() -> None:
    in_comment, in_caption, in_post, in_page_comment = _events(
        changes=[
            {"field": "mentions", "value": {"media_id": "m1", "comment_id": "c1"}},
            {"field": "mentions", "value": {"media_id": "m2"}},
            {
                "field": "mention",
                "value": {
                    "item": "post",
                    "verb": "add",
                    "post_id": "u9_1",
                    "sender_id": "u9",
                    "sender_name": "Caro",
                    "message": "Gracias @pagina",
                },
            },
            {
                "field": "mention",
                "value": {"item": "comment", "verb": "add", "post_id": "u9_1", "comment_id": "u9_1_c1"},
            },
        ]
    )
    assert (in_comment.object_external_id, in_comment.post_external_id) == ("c1", "m1")
    assert (in_caption.object_external_id, in_caption.post_external_id) == ("m2", "m2")
    assert (in_post.kind, in_post.action, in_post.object_external_id) == (
        EventKind.MENTION,
        EventAction.CREATED,
        "u9_1",
    )
    assert (in_post.actor_id, in_post.actor_name, in_post.text) == ("u9", "Caro", "Gracias @pagina")
    assert (in_page_comment.object_external_id, in_page_comment.post_external_id) == ("u9_1_c1", "u9_1")


def test_un_mensaje_trae_la_persona_los_adjuntos_y_si_es_un_eco() -> None:
    inbound, echo = _events(
        messaging=[
            {
                "sender": {"id": "u3"},
                "recipient": {"id": "p1"},
                "timestamp": 1795000002000,
                "message": {
                    "mid": "mid.1",
                    "attachments": [
                        {"type": "image", "payload": {"url": "https://cdn.ejemplo/foto.jpg"}},
                        {"type": "image", "payload": {"url": "https://cdn.ejemplo/s.png", "sticker_id": 369}},
                        {"type": "fallback", "payload": {"title": "Un link"}},
                    ],
                },
            },
            {
                "sender": {"id": "p1"},
                "recipient": {"id": "u3"},
                "message": {"mid": "mid.2", "text": "Hola", "is_echo": True},
            },
        ]
    )
    assert (inbound.conversation_external_id, inbound.actor_id, inbound.from_asset) == ("u3", "u3", False)
    assert [(a.kind, a.url, a.name) for a in inbound.attachments] == [
        (AttachmentKind.IMAGE, "https://cdn.ejemplo/foto.jpg", None),
        (AttachmentKind.STICKER, "https://cdn.ejemplo/s.png", None),
        (AttachmentKind.OTHER, None, "Un link"),
    ]
    assert (echo.conversation_external_id, echo.actor_id, echo.from_asset) == ("u3", "p1", True)
    item = from_event(echo)
    assert item is not None
    assert (item.thread_external_id, item.from_asset) == ("u3", True)


def test_los_avisos_de_entregado_y_leido() -> None:
    delivered, delivered_too, all_delivered, read, read_one = _events(
        messaging=[
            {"sender": {"id": "u3"}, "delivery": {"mids": ["mid.1", "mid.2", 7], "watermark": 1795000003000}},
            {"sender": {"id": "u3"}, "timestamp": 1795000004000, "delivery": {"mids": []}},
            {"sender": {"id": "u3"}, "read": {"watermark": 1795000005000}},
            {"sender": {"id": "u4"}, "timestamp": 1795000006000, "read": {"mid": "mid.9"}},
        ]
    )
    assert [(e.object_external_id, e.status) for e in (delivered, delivered_too, all_delivered)] == [
        ("mid.1", DeliveryStatus.DELIVERED),
        ("mid.2", DeliveryStatus.DELIVERED),
        (None, DeliveryStatus.DELIVERED),
    ]
    assert delivered.occurred_at == datetime.fromtimestamp(1795000003, UTC)
    assert all_delivered.occurred_at == datetime.fromtimestamp(1795000004, UTC)
    assert (read.object_external_id, read.status, read.conversation_external_id) == (
        None,
        DeliveryStatus.READ,
        "u3",
    )
    assert read.occurred_at == datetime.fromtimestamp(1795000005, UTC)
    assert (read_one.object_external_id, read_one.occurred_at) == (
        "mid.9",
        datetime.fromtimestamp(1795000006, UTC),
    )
    assert from_event(read) is None


async def test_los_mensajes_leidos_traen_sus_adjuntos(fake: FakeGraph, graph: GraphClient) -> None:
    fake.on(
        "GET",
        "t_1/messages",
        {
            "data": [
                {
                    "id": "m1",
                    "from": {"id": "u1"},
                    "attachments": {
                        "data": [
                            {
                                "id": "a1",
                                "mime_type": "image/jpeg",
                                "image_data": {"url": "https://cdn/f.jpg"},
                            },
                            {"id": "a2", "video_data": {"url": "https://cdn/v.mp4"}},
                            {"id": "a3", "mime_type": "audio/mp4", "file_url": "https://cdn/a.m4a"},
                            {"id": "a4", "name": "contrato.pdf", "file_url": "https://cdn/c.pdf"},
                        ]
                    },
                }
            ]
        },
    )
    (message,) = await MetaMessagingGateway(graph).list_messages(
        PAGE, TOKEN, conversation_id="t_1", limit=None
    )
    assert "attachments" in str(fake.calls[-1].params["fields"])
    assert [(a.kind, a.url, a.media_id, a.name) for a in message.attachments] == [
        (AttachmentKind.IMAGE, "https://cdn/f.jpg", "a1", None),
        (AttachmentKind.VIDEO, "https://cdn/v.mp4", "a2", None),
        (AttachmentKind.AUDIO, "https://cdn/a.m4a", "a3", None),
        (AttachmentKind.FILE, "https://cdn/c.pdf", "a4", "contrato.pdf"),
    ]


async def test_suscribir_una_pagina_a_la_app(fake: FakeGraph) -> None:
    fake.on("POST", "p1/subscribed_apps", {"success": True})
    fake.on("DELETE", "p1/subscribed_apps", {"success": True})
    webhooks = meta_webhooks(config(), fake)
    await webhooks.subscribe(PAGE, TOKEN)
    assert fake.calls[-1].params["subscribed_fields"] == "feed,mention"
    # Los avisos de Instagram dependen de la suscripción de su página.
    await webhooks.subscribe(INSTAGRAM, TOKEN, fields=MESSAGE_FIELDS)
    assert fake.calls[-1].path == "p1/subscribed_apps"
    assert fake.calls[-1].params["subscribed_fields"] == (
        "messages,message_echoes,message_deliveries,message_reads"
    )
    await webhooks.unsubscribe(PAGE, TOKEN)
    assert (fake.calls[-1].method, fake.calls[-1].path) == ("DELETE", "p1/subscribed_apps")
    with pytest.raises(ProviderError):
        await webhooks.subscribe(ORPHAN, TOKEN)
