"""Mailchimp cumple el contrato común de las redes."""

from __future__ import annotations

from typing_extensions import override

from omnisocial import ErrorKind, NetworkSpec, Provider
from omnisocial.mailchimp import SPEC, MailchimpConfig, mailchimp_provider
from omnisocial.network import HttpResponse
from omnisocial.testing import FakeTransport, NetworkHarness, ProviderContract
from tests.adapters.mailchimp.samples import (
    ACCOUNT,
    ACTIVITY,
    AUDIENCE,
    AUDIENCES,
    BASE,
    METADATA,
    METADATA_URL,
    REPORTS,
    TOKEN_URL,
    problem,
)

_PROBLEMS = {
    ErrorKind.TOKEN_DEAD: (401, "API Key Invalid"),
    ErrorKind.MISSING_PERMISSION: (403, "Forbidden"),
    ErrorKind.RATE_LIMITED: (429, "Too Many Requests"),
}


class MailchimpHarness(NetworkHarness):
    def __init__(self) -> None:
        self.transport = FakeTransport(base=BASE)

    @property
    @override
    def spec(self) -> NetworkSpec:
        return SPEC

    @override
    def provider(self) -> Provider:
        return mailchimp_provider(MailchimpConfig(client_id="app", client_secret="secreto"), self.transport)

    @override
    def has_scopes(self) -> bool:
        return False

    @override
    def script_connection(self) -> None:
        self.transport.on("POST", TOKEN_URL, {"access_token": "acceso-1", "expires_in": 0, "scope": None})
        self.transport.on("GET", METADATA_URL, METADATA)
        self.transport.on("GET", "", ACCOUNT)
        self.transport.on("GET", "lists", AUDIENCES)
        self.transport.on("GET", "reports", REPORTS)
        self.transport.on("GET", f"lists/{AUDIENCE}", {"stats": {"member_count": 1200}})
        self.transport.on("GET", f"lists/{AUDIENCE}/activity", ACTIVITY)

    @override
    def error(self, kind: ErrorKind) -> HttpResponse | None:
        found = _PROBLEMS.get(kind)
        return problem(*found) if found else None


class TestMailchimpCumpleElContrato(ProviderContract):
    @override
    def harness(self) -> NetworkHarness:
        return MailchimpHarness()
