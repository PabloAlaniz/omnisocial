"""Las métricas de una audiencia: cuántos suscriptores tiene y su actividad día por día."""

from __future__ import annotations

import operator
from collections.abc import Sequence
from datetime import UTC, datetime, time

from typing_extensions import override

from omnisocial.adapters.providers.mailchimp.client import MailchimpClient
from omnisocial.adapters.providers.mailchimp.config import MAILCHIMP_AUDIENCE
from omnisocial.domain.metrics import (
    CanonicalMetric,
    CatalogEntry,
    MetricCatalog,
    MetricPoint,
    MetricSeries,
    Period,
)
from omnisocial.domain.window import TimeWindow
from omnisocial.network import Asset, Clock, InsightsReader, Token, as_dict, as_list, as_number, as_str

API_VERSION = "3.0"

MEMBER_COUNT = "member_count"
"""Los suscriptores de la audiencia al momento de leer. Mailchimp no da la serie diaria del total."""

ACTIVITY = (
    "emails_sent",
    "unique_opens",
    "recipient_clicks",
    "hard_bounce",
    "soft_bounce",
    "subs",
    "unsubs",
    "other_adds",
    "other_removes",
)
"""Lo que `/lists/{id}/activity` informa por día. No cuenta lo que mandan las automatizaciones."""

ACTIVITY_DAYS = 180
"""Hasta dónde llega la actividad diaria: Mailchimp no guarda más."""

DEFAULT_CATALOG = MetricCatalog((CatalogEntry(MAILCHIMP_AUDIENCE, CanonicalMetric.FOLLOWERS, MEMBER_COUNT),))


def _day(value: object) -> datetime | None:
    """El final del día (`2026-11-30`), en UTC."""
    text = as_str(value)
    try:
        return datetime.combine(datetime.fromisoformat(text).date(), time.max, UTC) if text else None
    except ValueError:
        return None


class MailchimpInsights(InsightsReader):
    def __init__(
        self, client: MailchimpClient, clock: Clock, catalog: MetricCatalog = DEFAULT_CATALOG
    ) -> None:
        self._client = client
        self._clock = clock
        self._catalog = catalog

    @property
    @override
    def catalog(self) -> MetricCatalog:
        return self._catalog

    @property
    @override
    def api_version(self) -> str:
        return API_VERSION

    @override
    async def read(
        self, asset: Asset, token: Token, *, metrics: Sequence[str], period: Period, window: TimeWindow
    ) -> Sequence[MetricSeries]:
        """Lee lo pedido que existe y saltea lo demás. La actividad es siempre diaria; el total de
        suscriptores, una foto del momento. `period` no cambia nada."""
        series: list[MetricSeries] = []
        if MEMBER_COUNT in metrics:
            series.extend(await self._members(asset, token))
        wanted = [name for name in ACTIVITY if name in metrics]
        if wanted:
            series.extend(await self._activity(asset, token, wanted, window))
        return series

    async def _members(self, asset: Asset, token: Token) -> list[MetricSeries]:
        data = await self._client.get(f"lists/{asset.external_id}", token, {"fields": "stats.member_count"})
        count = as_number(as_dict(data.get("stats")).get(MEMBER_COUNT))
        if count is None:
            return []
        return [MetricSeries(MEMBER_COUNT, Period.LIFETIME, (MetricPoint(self._clock.now(), count),))]

    async def _activity(
        self, asset: Asset, token: Token, wanted: Sequence[str], window: TimeWindow
    ) -> list[MetricSeries]:
        data = await self._client.get(f"lists/{asset.external_id}/activity", token, {"count": ACTIVITY_DAYS})
        days = sorted(
            ((moment, row) for row in as_list(data.get("activity")) if (moment := _day(row.get("day")))),
            key=operator.itemgetter(0),
        )
        return [
            MetricSeries(
                name,
                Period.DAY,
                tuple(
                    MetricPoint(moment, value)
                    for moment, row in days
                    if window.contains(moment) and (value := as_number(row.get(name))) is not None
                ),
            )
            for name in wanted
        ]
