"""Webhooks de Meta: suscripción, firma y traducción de los avisos."""

from __future__ import annotations

import hmac
import json
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime

from omniwebhook import Verifier, hmac_body_scheme
from typing_extensions import override

from omnisocial.adapters.http.payload import as_dict, as_list
from omnisocial.adapters.providers.meta.config import META, MetaConfig
from omnisocial.adapters.providers.meta.graph import GraphClient, as_str, parse_time
from omnisocial.adapters.providers.meta.messaging import page_id
from omnisocial.application.ports import WebhookParser
from omnisocial.domain.asset import Asset
from omnisocial.domain.messaging import Attachment, AttachmentKind, DeliveryStatus
from omnisocial.domain.token import Token
from omnisocial.domain.webhooks import EventAction, EventKind, SocialEvent

SIGNATURE_HEADER = "x-hub-signature-256"

_ACTIONS = {
    "add": EventAction.CREATED,
    "edited": EventAction.UPDATED,
    "edit": EventAction.UPDATED,
    "update": EventAction.UPDATED,
    "hide": EventAction.UPDATED,
    "unhide": EventAction.UPDATED,
    "remove": EventAction.DELETED,
    "delete": EventAction.DELETED,
}
_POST_ITEMS = frozenset({"post", "status", "photo", "video", "share"})
_ATTACHMENT_KINDS = {
    "image": AttachmentKind.IMAGE,
    "video": AttachmentKind.VIDEO,
    "audio": AttachmentKind.AUDIO,
    "file": AttachmentKind.FILE,
    "location": AttachmentKind.LOCATION,
}

COMMENT_FIELDS = ("feed", "mention")
"""Lo que hay que suscribir en una página para recibir sus comentarios y menciones."""
MESSAGE_FIELDS = ("messages", "message_echoes", "message_deliveries", "message_reads")
"""Lo que hay que suscribir para recibir sus mensajes. Pide el permiso de mensajes de la página."""


def verify_subscription(query: Mapping[str, str], expected_token: str | None) -> str | None:
    """El GET con que Meta confirma la URL del webhook. Devuelve el `hub.challenge` a responder, o `None`."""
    if not expected_token or query.get("hub.mode") != "subscribe":
        return None
    given = query.get("hub.verify_token", "")
    if not hmac.compare_digest(given.encode(), expected_token.encode()):
        return None
    return query.get("hub.challenge")


class MetaWebhookParser(WebhookParser):
    def __init__(self, config: MetaConfig) -> None:
        _, app_secret = config.require_app
        self._config = config
        self._verifier = hmac_body_scheme(
            secrets=[secret for secret in (app_secret, *config.previous_app_secrets) if secret],
            header=SIGNATURE_HEADER,
            prefix="sha256=",
            name="meta",
        )

    @override
    def handshake(self, query: Mapping[str, str]) -> str | None:
        return verify_subscription(query, self._config.webhook_verify_token)

    @property
    @override
    def verifier(self) -> Verifier:
        """`X-Hub-Signature-256: sha256=<hex>`: HMAC-SHA256 del cuerpo crudo con el secreto de la app.

        Meta no manda un id de entrega, así que la clave del aviso es la huella del cuerpo: los reintentos
        llegan con el mismo cuerpo y se reconocen como duplicados.
        """
        return self._verifier

    @override
    def parse(self, body: bytes, *, query: Mapping[str, str] | None = None) -> Sequence[SocialEvent]:
        try:
            payload = as_dict(json.loads(body))
        except (ValueError, RecursionError):
            return []
        events: list[SocialEvent] = []
        for entry in as_list(payload.get("entry")):
            asset_id = as_str(entry.get("id"))
            if not asset_id:
                continue
            occurred = parse_time(entry.get("time"))
            events.extend(
                _change(_Change(asset_id, as_dict(change.get("value")), change, occurred))
                for change in as_list(entry.get("changes"))
            )
            for item in as_list(entry.get("messaging")):
                events.extend(_messaging(asset_id, item))
        return events


@dataclass(frozen=True, slots=True)
class _Change:
    """Un cambio de `entry.changes`, con lo que comparten todos los eventos que salen de él."""

    asset_id: str
    value: dict[str, object]
    raw: dict[str, object]
    occurred: datetime | None

    def text(self, key: str) -> str | None:
        return as_str(self.value.get(key))

    def event(
        self,
        kind: EventKind,
        action: EventAction,
        object_id: str | None,
        *,
        text: str | None = None,
        post: str | None = None,
        parent: str | None = None,
    ) -> SocialEvent:
        author = as_dict(self.value.get("from"))
        actor_id = as_str(author.get("id")) or self.text("sender_id")
        return SocialEvent(
            provider=META,
            kind=kind,
            action=action,
            asset_external_id=self.asset_id,
            object_external_id=object_id,
            occurred_at=parse_time(self.value.get("created_time")) or self.occurred,
            actor_id=actor_id,
            text=text,
            actor_name=as_str(author.get("name"))
            or as_str(author.get("username"))
            or self.text("sender_name"),
            conversation_external_id=parent or post,
            post_external_id=post,
            from_asset=actor_id == self.asset_id,
            raw=self.raw,
        )

    def other(self) -> SocialEvent:
        return self.event(EventKind.OTHER, EventAction.UNKNOWN, None)


def _action(change: _Change) -> EventAction:
    return _ACTIONS.get(change.text("verb") or "", EventAction.UNKNOWN)


def _feed(change: _Change) -> SocialEvent:
    """Lo que pasa en el muro de una página: publicaciones y comentarios."""
    item = change.text("item")
    post = change.text("post_id")
    if item == "comment":
        parent = change.text("parent_id")
        return change.event(
            EventKind.COMMENT,
            _action(change),
            change.text("comment_id"),
            text=change.text("message"),
            post=post,
            # En un comentario de primer nivel Meta repite la publicación como `parent_id`.
            parent=parent if parent != post else None,
        )
    if item in _POST_ITEMS:
        return change.event(EventKind.POST, _action(change), post, text=change.text("message"))
    return change.other()


def _instagram_comment(change: _Change) -> SocialEvent:
    return change.event(
        EventKind.COMMENT,
        EventAction.CREATED,
        change.text("id"),
        text=change.text("text"),
        post=as_str(as_dict(change.value.get("media")).get("id")),
        parent=change.text("parent_id"),
    )


def _instagram_mention(change: _Change) -> SocialEvent:
    """Alguien nombró la cuenta en un comentario o en el pie de una publicación ajena."""
    media = change.text("media_id")
    return change.event(
        EventKind.MENTION, EventAction.CREATED, change.text("comment_id") or media, post=media
    )


def _page_mention(change: _Change) -> SocialEvent:
    """Alguien nombró la página en una publicación o en un comentario."""
    post = change.text("post_id")
    return change.event(
        EventKind.MENTION,
        _action(change),
        change.text("comment_id") or post,
        text=change.text("message"),
        post=post,
    )


_FIELDS: dict[str, Callable[[_Change], SocialEvent]] = {
    "feed": _feed,
    "comments": _instagram_comment,
    "live_comments": _instagram_comment,
    "mentions": _instagram_mention,
    "mention": _page_mention,
}


def _change(change: _Change) -> SocialEvent:
    handler = _FIELDS.get(as_str(change.raw.get("field")) or "")
    return handler(change) if handler is not None else change.other()


def _attachment(item: dict[str, object]) -> Attachment:
    payload = as_dict(item.get("payload"))
    kind = _ATTACHMENT_KINDS.get(as_str(item.get("type")) or "", AttachmentKind.OTHER)
    if payload.get("sticker_id") is not None:
        kind = AttachmentKind.STICKER
    return Attachment(kind=kind, url=as_str(payload.get("url")), name=as_str(payload.get("title")))


def _messaging(asset_id: str, item: dict[str, object]) -> Iterator[SocialEvent]:
    """Un elemento de `entry.messaging`: un mensaje, o hasta dónde llegó uno que mandó la página."""
    sender = as_str(as_dict(item.get("sender")).get("id"))
    moment = parse_time(item.get("timestamp"))
    message = as_dict(item.get("message"))
    if message:
        yield _message(asset_id, item, message)

    def reached(status: DeliveryStatus, message_id: str | None, watermark: object) -> SocialEvent:
        return SocialEvent(
            provider=META,
            kind=EventKind.MESSAGE,
            action=EventAction.UPDATED,
            asset_external_id=asset_id,
            object_external_id=message_id,
            occurred_at=parse_time(watermark) or moment,
            actor_id=sender,
            conversation_external_id=sender,
            status=status,
            raw=item,
        )

    delivery = as_dict(item.get("delivery"))
    if delivery:
        listed = delivery.get("mids")
        mids: list[str | None] = (
            [mid for mid in listed if isinstance(mid, str)] if isinstance(listed, list) else []
        )
        # Sin ids, la marca de agua dice que llegó todo lo anterior a ese momento.
        for mid in mids or [None]:
            yield reached(DeliveryStatus.DELIVERED, mid, delivery.get("watermark"))
    read = as_dict(item.get("read"))
    if read:
        yield reached(DeliveryStatus.READ, as_str(read.get("mid")), read.get("watermark"))


def _message(asset_id: str, item: dict[str, object], message: dict[str, object]) -> SocialEvent:
    sender = as_str(as_dict(item.get("sender")).get("id"))
    # Un eco es un mensaje que mandó la página (desde la app de la red, por ejemplo): la persona es el
    # destinatario.
    echo = message.get("is_echo") is True
    person = as_str(as_dict(item.get("recipient")).get("id")) if echo else sender
    return SocialEvent(
        provider=META,
        kind=EventKind.MESSAGE,
        action=EventAction.DELETED if message.get("is_deleted") is True else EventAction.CREATED,
        asset_external_id=asset_id,
        object_external_id=as_str(message.get("mid")),
        occurred_at=parse_time(item.get("timestamp")),
        actor_id=sender,
        text=as_str(message.get("text")),
        conversation_external_id=person,
        attachments=tuple(_attachment(a) for a in as_list(message.get("attachments"))),
        from_asset=echo,
        raw=item,
    )


class MetaWebhooks:
    """Suscribe una página a la app, que es lo que hace que Meta empiece a mandar sus avisos.

    Los avisos de una cuenta de Instagram llegan cuando su página conectada está suscripta: se suscribe
    la página, también para un activo de Instagram.
    """

    def __init__(self, graph: GraphClient) -> None:
        self._graph = graph

    async def subscribe(self, asset: Asset, token: Token, *, fields: Sequence[str] = COMMENT_FIELDS) -> None:
        """Hay que llamarlo una vez por página, con su token, después de conectarla.

        `fields` reemplaza lo que estaba suscripto. Un campo cuyo permiso falta hace fallar la llamada
        entera: `MESSAGE_FIELDS` solo cuando la app tiene el permiso de mensajes.
        """
        await self._graph.post(
            f"{page_id(asset)}/subscribed_apps",
            token.access_token,
            params={"subscribed_fields": ",".join(fields)},
        )

    async def unsubscribe(self, asset: Asset, token: Token) -> None:
        await self._graph.delete(f"{page_id(asset)}/subscribed_apps", token.access_token)
