"""Mailchimp. `pip install omnisocial[httpx]` para el transporte por defecto."""

from omnisocial.adapters.providers.mailchimp.config import (
    CONNECT_SCOPES,
    LOGIN_SCOPES,
    MAILCHIMP,
    MAILCHIMP_AUDIENCE,
    MailchimpConfig,
)
from omnisocial.adapters.providers.mailchimp.insights import ACTIVITY, DEFAULT_CATALOG, MEMBER_COUNT
from omnisocial.adapters.providers.mailchimp.post_insights import DOMAINS, LINKS, LOCATIONS, TIMESERIES
from omnisocial.adapters.providers.mailchimp.provider import mailchimp_provider
from omnisocial.adapters.providers.mailchimp.spec import ERRORS, SPEC

__all__ = [
    "ACTIVITY",
    "CONNECT_SCOPES",
    "DEFAULT_CATALOG",
    "DOMAINS",
    "ERRORS",
    "LINKS",
    "LOCATIONS",
    "LOGIN_SCOPES",
    "MAILCHIMP",
    "MAILCHIMP_AUDIENCE",
    "MEMBER_COUNT",
    "SPEC",
    "TIMESERIES",
    "MailchimpConfig",
    "mailchimp_provider",
]
