"""Los envíos de una audiencia, con sus números (`/reports`)."""

from __future__ import annotations

from collections.abc import AsyncIterator, Sequence
from datetime import UTC, datetime

from typing_extensions import override

from omnisocial.adapters.providers.mailchimp.client import MailchimpClient
from omnisocial.domain.content import Post
from omnisocial.domain.window import TimeWindow
from omnisocial.network import (
    Asset,
    ContentReader,
    Params,
    Token,
    as_count,
    as_dict,
    as_number,
    as_str,
    parse_iso,
)

COUNTERS: tuple[tuple[str | None, str, str], ...] = (
    (None, "emails_sent", "emails_sent"),
    (None, "unsubscribed", "unsubscribed"),
    (None, "abuse_reports", "abuse_reports"),
    ("bounces", "hard_bounces", "hard_bounces"),
    ("bounces", "soft_bounces", "soft_bounces"),
    ("bounces", "syntax_errors", "syntax_errors"),
    ("forwards", "forwards_count", "forwards_count"),
    ("forwards", "forwards_opens", "forwards_opens"),
    ("opens", "opens_total", "opens_total"),
    ("opens", "unique_opens", "unique_opens"),
    ("opens", "open_rate", "open_rate"),
    ("clicks", "clicks_total", "clicks_total"),
    ("clicks", "unique_clicks", "unique_clicks"),
    ("clicks", "unique_subscriber_clicks", "unique_subscriber_clicks"),
    ("clicks", "click_rate", "click_rate"),
    ("ecommerce", "total_orders", "total_orders"),
    ("ecommerce", "total_spent", "total_spent"),
    ("ecommerce", "total_revenue", "total_revenue"),
    ("list_stats", "open_rate", "list_open_rate"),
    ("list_stats", "click_rate", "list_click_rate"),
    ("list_stats", "sub_rate", "list_sub_rate"),
    ("list_stats", "unsub_rate", "list_unsub_rate"),
    ("industry_stats", "open_rate", "industry_open_rate"),
    ("industry_stats", "click_rate", "industry_click_rate"),
    ("industry_stats", "bounce_rate", "industry_bounce_rate"),
    ("industry_stats", "unsub_rate", "industry_unsub_rate"),
    ("industry_stats", "abuse_rate", "industry_abuse_rate"),
)
"""Dónde está cada número en el reporte (grupo y campo) y con qué nombre sale en `Post.metrics`.

Las tasas del envío (`open_rate`, `click_rate`) son fracciones de 0 a 1. Las de `list_stats` son el promedio
de la audiencia y van de 0 a 100; las de `industry_stats` son el promedio del rubro de la cuenta. Salen como
las manda Mailchimp, sin convertir.
"""


def metrics_of(report: dict[str, object]) -> dict[str, float]:
    """Los números que el reporte informa. Lo que falta no se inventa en cero."""
    found: dict[str, float] = {}
    for group, key, name in COUNTERS:
        source = report if group is None else as_dict(report.get(group))
        value = as_number(source.get(key))
        if value is not None:
            found[name] = value
    return found


def post_of(report: dict[str, object], *, permalink: str | None = None) -> Post | None:
    """Un envío como publicación: el asunto es el texto y las aperturas únicas, las vistas."""
    external_id = as_str(report.get("id"))
    audience = as_str(report.get("list_id"))
    if external_id is None or audience is None:
        return None
    return Post(
        external_id=external_id,
        asset_external_id=audience,
        created_at=parse_iso(report.get("send_time")),
        text=as_str(report.get("subject_line")) or as_str(report.get("campaign_title")),
        permalink=permalink,
        media_type=as_str(report.get("type")),
        share_count=as_count(as_dict(report.get("forwards")).get("forwards_count")),
        view_count=as_count(as_dict(report.get("opens")).get("unique_opens")),
        metrics=metrics_of(report),
        raw=report,
    )


def _iso(moment: datetime) -> str:
    return moment.astimezone(UTC).isoformat(timespec="seconds")


def _sent_at(post: Post) -> datetime:
    return post.created_at or datetime.min.replace(tzinfo=UTC)


class MailchimpCampaigns(ContentReader):
    """`/reports` trae los envíos de toda la cuenta y no deja filtrar por audiencia: se piden los de la
    ventana y se dejan los de la audiencia pedida, del más nuevo al más viejo."""

    def __init__(self, client: MailchimpClient) -> None:
        self._client = client

    @override
    async def list_posts(
        self, asset: Asset, token: Token, *, window: TimeWindow, limit: int | None
    ) -> Sequence[Post]:
        params: dict[str, str | int] = {}
        if window.since is not None:
            params["since_send_time"] = _iso(window.since)
        if window.until is not None:
            params["before_send_time"] = _iso(window.until)
        posts = [post async for post in self._sent(asset, token, params) if window.contains(post.created_at)]
        posts.sort(key=_sent_at, reverse=True)
        return posts if limit is None else posts[:limit]

    async def _sent(self, asset: Asset, token: Token, params: Params) -> AsyncIterator[Post]:
        async for page in self._client.pages("reports", token, key="reports", params=params):
            for report in page:
                post = post_of(report)
                if post is not None and post.asset_external_id == asset.external_id:
                    yield post
