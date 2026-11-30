"""El login de Mailchimp: el OAuth es el estándar, más un paso para saber dónde está la cuenta."""

from __future__ import annotations

from dataclasses import replace

from typing_extensions import override

from omnisocial.adapters.providers.mailchimp.client import MailchimpClient, api_error
from omnisocial.adapters.providers.mailchimp.config import MAILCHIMP
from omnisocial.adapters.providers.mailchimp.spec import SPEC, oauth_spec
from omnisocial.network import (
    Clock,
    Identity,
    IdentityReader,
    OAuthApp,
    ProviderError,
    Purpose,
    StandardOAuth,
    Token,
    as_dict,
    as_id,
    as_str,
)


class MailchimpIdentity(IdentityReader):
    """La cuenta de Mailchimp del token, sea de OAuth o una clave de API."""

    def __init__(self, client: MailchimpClient) -> None:
        self._client = client

    @override
    async def identity(self, token: Token) -> Identity:
        data = await self._client.get("", token, {"fields": "account_id,account_name,email"})
        external_id = as_id(data.get("account_id"))
        if external_id is None:
            raise ProviderError(MAILCHIMP, "Mailchimp no devolvió el id de la cuenta.")
        return Identity(
            provider=MAILCHIMP,
            external_id=external_id,
            name=as_str(data.get("account_name")),
            email=as_str(data.get("email")),
        )


class MailchimpOAuth(StandardOAuth):
    """El token de OAuth no dice en qué centro de datos está la cuenta: se pregunta después del canje y
    se anota en `Token.server`, que es de donde lo lee el cliente."""

    def __init__(self, client: MailchimpClient, clock: Clock) -> None:
        config = client.config
        if config.client_id is None or config.client_secret is None:
            raise ValueError("Para el OAuth de Mailchimp hacen falta `client_id` y `client_secret`.")
        network = replace(
            SPEC, oauth=oauth_spec(authorize_url=config.authorize_url, token_url=config.token_url)
        )
        app = OAuthApp(
            config.client_id, config.client_secret, scopes={Purpose.LOGIN: (), Purpose.CONNECT: ()}
        )
        super().__init__(
            network, app, transport=client.transport, clock=clock, identity=MailchimpIdentity(client)
        )
        self._client = client

    @override
    async def exchange_code(self, *, code: str, redirect_uri: str, code_verifier: str | None) -> Token:
        token = await super().exchange_code(code=code, redirect_uri=redirect_uri, code_verifier=code_verifier)
        return replace(token, server=await self._datacenter(token))

    async def _datacenter(self, token: Token) -> str:
        response = await self._client.transport.request(
            "GET",
            self._client.config.metadata_url,
            # Este endpoint pide el esquema `OAuth`, no `Bearer`.
            headers={"Authorization": f"OAuth {token.access_token}"},
        )
        if response.failed:
            raise api_error(response)
        found = as_str(as_dict(response.data).get("dc"))
        if found is None:
            raise ProviderError(MAILCHIMP, "Mailchimp no dijo en qué centro de datos está la cuenta.")
        return found
