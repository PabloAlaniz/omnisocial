"""Los activos de una cuenta de Mailchimp son sus audiencias."""

from __future__ import annotations

from collections.abc import Sequence

from typing_extensions import override

from omnisocial.adapters.providers.mailchimp.client import MailchimpClient
from omnisocial.adapters.providers.mailchimp.config import MAILCHIMP_AUDIENCE
from omnisocial.adapters.providers.mailchimp.spec import AUDIENCE_CAPABILITIES
from omnisocial.network import AssetDirectory, DiscoveredAsset, Token, as_str


class MailchimpAudiences(AssetDirectory):
    def __init__(self, client: MailchimpClient) -> None:
        self._client = client

    @override
    async def discover(self, token: Token) -> Sequence[DiscoveredAsset]:
        found: list[DiscoveredAsset] = []
        fields = {"fields": "lists.id,lists.name,total_items"}
        async for page in self._client.pages("lists", token, key="lists", params=fields):
            # Sin token propio: se usa el de la conexión, que es el de la cuenta.
            found.extend(
                DiscoveredAsset(
                    MAILCHIMP_AUDIENCE,
                    audience_id,
                    name=as_str(item.get("name")),
                    capabilities=AUDIENCE_CAPABILITIES,
                )
                for item in page
                if (audience_id := as_str(item.get("id")))
            )
        return found
