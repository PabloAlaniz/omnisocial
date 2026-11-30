"""Las redes disponibles y lo que cada una sabe hacer."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from importlib.metadata import entry_points
from typing import TypeVar

from omnisocial.application.ports import (
    AssetDirectory,
    CommentGateway,
    ContentReader,
    CredentialLogin,
    IdentityReader,
    InsightsReader,
    LookupReader,
    MessagingGateway,
    OAuthClient,
    PostInsightsReader,
    ProfileLookup,
    Publisher,
    ServerOAuth,
    TokenRefresher,
    WebhookParser,
)
from omnisocial.domain.errors import CapabilityNotSupported, UnknownProvider
from omnisocial.domain.provider import Capability, ProviderId
from omnisocial.domain.spec import NetworkSpec

ENTRY_POINT_GROUP = "omnisocial.providers"

T = TypeVar("T")


@dataclass(frozen=True, slots=True)
class Provider:
    """Una red con las capacidades que implementa. Lo que no trae, no lo soporta."""

    id: ProviderId
    oauth: OAuthClient | None = None
    assets: AssetDirectory | None = None
    content: ContentReader | None = None
    comments: CommentGateway | None = None
    messaging: MessagingGateway | None = None
    insights: InsightsReader | None = None
    webhooks: WebhookParser | None = None
    profiles: ProfileLookup | None = None
    publisher: Publisher | None = None
    server_oauth: ServerOAuth | None = None
    """OAuth en una red federada, donde la persona elige el servidor. Va en lugar de `oauth`."""
    credentials: CredentialLogin | None = None
    """Conectar con una credencial, sin OAuth."""
    lookups: LookupReader | None = None
    """Las consultas auxiliares para publicar. No es una capacidad aparte: acompaña a `publishing`."""
    identity: IdentityReader | None = None
    """Quién es el dueño de un token sin pasar por OAuth. Si falta, se usa el del OAuth."""
    post_insights: PostInsightsReader | None = None
    """El detalle de una publicación: sus números y sus desgloses."""
    spec: NetworkSpec | None = None
    """La descripción de la red: de ahí salen la matriz de capacidades y el contrato común."""

    @property
    def capabilities(self) -> frozenset[Capability]:
        present = {
            Capability.LOGIN: self.oauth or self.server_oauth,
            Capability.CREDENTIALS: self.credentials,
            Capability.ASSETS: self.assets,
            Capability.CONTENT: self.content,
            Capability.COMMENTS: self.comments,
            Capability.MESSAGING: self.messaging,
            Capability.INSIGHTS: self.insights,
            Capability.POST_INSIGHTS: self.post_insights,
            Capability.WEBHOOKS: self.webhooks,
            Capability.PUBLIC_PROFILES: self.profiles,
            Capability.PUBLISHING: self.publisher,
        }
        return frozenset(c for c, component in present.items() if component is not None)

    def _require(self, component: T | None, capability: Capability) -> T:
        if component is None:
            raise CapabilityNotSupported(self.id, capability)
        return component

    def require_oauth(self) -> OAuthClient:
        return self._require(self.oauth, Capability.LOGIN)

    def require_assets(self) -> AssetDirectory:
        return self._require(self.assets, Capability.ASSETS)

    def require_content(self) -> ContentReader:
        return self._require(self.content, Capability.CONTENT)

    def require_comments(self) -> CommentGateway:
        return self._require(self.comments, Capability.COMMENTS)

    def require_messaging(self) -> MessagingGateway:
        return self._require(self.messaging, Capability.MESSAGING)

    def require_insights(self) -> InsightsReader:
        return self._require(self.insights, Capability.INSIGHTS)

    def require_post_insights(self) -> PostInsightsReader:
        return self._require(self.post_insights, Capability.POST_INSIGHTS)

    def require_webhooks(self) -> WebhookParser:
        return self._require(self.webhooks, Capability.WEBHOOKS)

    def require_identity(self) -> IdentityReader:
        """El lector de identidad propio, o el del OAuth si la red no trae uno aparte."""
        reader = self.identity or self.oauth
        if reader is None:
            raise CapabilityNotSupported(self.id, Capability.LOGIN)
        return reader

    def require_credentials(self) -> CredentialLogin:
        return self._require(self.credentials, Capability.CREDENTIALS)

    @property
    def refresher(self) -> TokenRefresher | None:
        """Quien renueva y revoca los tokens de esta red, sea cual sea la forma de conectar."""
        return self.oauth or self.server_oauth or self.credentials

    def require_publisher(self) -> Publisher:
        return self._require(self.publisher, Capability.PUBLISHING)

    def require_profiles(self) -> ProfileLookup:
        return self._require(self.profiles, Capability.PUBLIC_PROFILES)


class ProviderRegistry:
    def __init__(self, providers: Iterable[Provider] = ()) -> None:
        self._providers: dict[ProviderId, Provider] = {}
        for provider in providers:
            self.register(provider)

    def register(self, provider: Provider) -> None:
        if provider.id in self._providers:
            raise ValueError(f"Ya hay una red registrada como '{provider.id}'.")
        self._providers[provider.id] = provider

    def get(self, provider_id: str) -> Provider:
        try:
            return self._providers[ProviderId(provider_id)]
        except KeyError:
            raise UnknownProvider(provider_id) from None

    def __contains__(self, provider_id: object) -> bool:
        return provider_id in self._providers

    @property
    def ids(self) -> tuple[ProviderId, ...]:
        return tuple(self._providers)


def load_entry_point(name: str) -> object:
    """La fábrica que un paquete externo publicó en el grupo `omnisocial.providers`.

    Así una red nueva se suma instalando un paquete, sin tocar este. La fábrica recibe la configuración
    que haga falta y devuelve un `Provider`.
    """
    for entry in entry_points(group=ENTRY_POINT_GROUP):
        if entry.name == name:
            return entry.load()
    raise UnknownProvider(name)
