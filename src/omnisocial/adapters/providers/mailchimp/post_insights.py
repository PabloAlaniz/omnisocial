"""El detalle de un envío: sus números al día y cómo se reparten por link, dominio, país y hora."""

from __future__ import annotations

import asyncio
from collections.abc import Sequence

from typing_extensions import override

from omnisocial.adapters.providers.mailchimp.client import MailchimpClient, api_error, is_id
from omnisocial.adapters.providers.mailchimp.content import post_of
from omnisocial.domain.content import Breakdown, BreakdownRow, PostInsights
from omnisocial.network import Asset, Params, PostInsightsReader, Token, as_dict, as_list, as_number, as_str

_NOT_FOUND = 404

LINKS = "links"
DOMAINS = "domains"
LOCATIONS = "locations"
TIMESERIES = "timeseries"

LINK_VALUES = ("total_clicks", "unique_clicks", "click_percentage", "unique_click_percentage")
DOMAIN_VALUES = (
    "emails_sent",
    "delivered",
    "bounces",
    "opens",
    "clicks",
    "unsubs",
    "emails_pct",
    "bounces_pct",
    "opens_pct",
    "clicks_pct",
    "unsubs_pct",
)
LOCATION_VALUES = ("opens",)
TIMESERIES_VALUES = ("emails_sent", "unique_opens", "recipients_clicks")

MAX_ROWS = 100
"""Cuántos links y cuántos lugares se piden, como mucho."""


def _rows(items: Sequence[dict[str, object]], label: str, values: Sequence[str]) -> tuple[BreakdownRow, ...]:
    """Una fila por elemento con etiqueta. De cada una, solo los números que la red informó."""
    return tuple(
        BreakdownRow(
            name, {key: number for key in values if (number := as_number(item.get(key))) is not None}
        )
        for item in items
        if (name := as_str(item.get(label)))
    )


def _place(item: dict[str, object]) -> dict[str, object]:
    """El lugar como `AR` o `AR-B` (país y región)."""
    country, region = as_str(item.get("country_code")), as_str(item.get("region"))
    return {**item, "place": f"{country}-{region}" if country and region else country}


class MailchimpCampaignInsights(PostInsightsReader):
    def __init__(self, client: MailchimpClient) -> None:
        self._client = client

    @override
    async def read_post(self, asset: Asset, token: Token, *, post_id: str) -> PostInsights | None:
        # El id va en la ruta: uno que no tiene la forma de un id de Mailchimp no existe.
        if not is_id(post_id):
            return None
        report = await self._optional(f"reports/{post_id}", token)
        if report is None or as_str(report.get("list_id")) != asset.external_id:
            return None
        clicks, domains, places, campaign = await asyncio.gather(
            self._client.get(
                f"reports/{post_id}/click-details",
                token,
                {"count": MAX_ROWS, "sort_field": "total_clicks", "sort_dir": "DESC"},
            ),
            self._client.get(f"reports/{post_id}/domain-performance", token),
            self._client.get(f"reports/{post_id}/locations", token, {"count": MAX_ROWS}),
            # Un email de una automatización tiene reporte pero no es una campaña: queda sin link.
            self._optional(f"campaigns/{post_id}", token, {"fields": "archive_url,long_archive_url"}),
        )
        archive = campaign or {}
        post = post_of(
            report,
            permalink=as_str(archive.get("long_archive_url")) or as_str(archive.get("archive_url")),
        )
        if post is None:
            return None
        return PostInsights(
            post,
            (
                Breakdown(LINKS, _rows(as_list(clicks.get("urls_clicked")), "url", LINK_VALUES)),
                Breakdown(DOMAINS, _rows(as_list(domains.get("domains")), "domain", DOMAIN_VALUES)),
                Breakdown(
                    LOCATIONS,
                    _rows([_place(p) for p in as_list(places.get("locations"))], "place", LOCATION_VALUES),
                ),
                Breakdown(
                    TIMESERIES, _rows(as_list(report.get("timeseries")), "timestamp", TIMESERIES_VALUES)
                ),
            ),
        )

    async def _optional(
        self, path: str, token: Token, params: Params | None = None
    ) -> dict[str, object] | None:
        """Lo pedido, o `None` si Mailchimp dice que no existe."""
        response = await self._client.call(path, token, params)
        if response.status == _NOT_FOUND:
            return None
        if response.failed:
            raise api_error(response)
        return as_dict(response.data)
