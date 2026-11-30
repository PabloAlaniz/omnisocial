"""Arma el proveedor de Mailchimp."""

from __future__ import annotations

from omnisocial.adapters.providers.mailchimp.assets import MailchimpAudiences
from omnisocial.adapters.providers.mailchimp.client import MailchimpClient
from omnisocial.adapters.providers.mailchimp.config import MAILCHIMP, MailchimpConfig
from omnisocial.adapters.providers.mailchimp.content import MailchimpCampaigns
from omnisocial.adapters.providers.mailchimp.insights import DEFAULT_CATALOG, MailchimpInsights
from omnisocial.adapters.providers.mailchimp.oauth import MailchimpIdentity, MailchimpOAuth
from omnisocial.adapters.providers.mailchimp.post_insights import MailchimpCampaignInsights
from omnisocial.adapters.providers.mailchimp.spec import SPEC
from omnisocial.domain.metrics import MetricCatalog
from omnisocial.network import Clock, HttpTransport, Provider, SystemClock


def mailchimp_provider(
    config: MailchimpConfig,
    transport: HttpTransport,
    *,
    clock: Clock | None = None,
    catalog: MetricCatalog = DEFAULT_CATALOG,
) -> Provider:
    """Las audiencias como activos, sus envíos con números, el detalle de cada envío y la actividad diaria.

    Con `client_id` y `client_secret`, la cuenta se conecta con el diálogo de OAuth. Sin ellos, cargando una
    clave de API con `register_system_connection`; eso también anda con la app configurada.
    """
    clock = clock or SystemClock()
    client = MailchimpClient(config, transport)
    has_app = config.client_id is not None and config.client_secret is not None
    return Provider(
        id=MAILCHIMP,
        oauth=MailchimpOAuth(client, clock) if has_app else None,
        identity=MailchimpIdentity(client),
        assets=MailchimpAudiences(client),
        content=MailchimpCampaigns(client),
        insights=MailchimpInsights(client, clock, catalog),
        post_insights=MailchimpCampaignInsights(client),
        spec=SPEC,
    )
