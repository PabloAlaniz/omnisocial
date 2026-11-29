"""Fuzzing de los avisos: un cuerpo cualquiera se traduce a eventos o a nada, nunca a una excepción.

`parse` recibe avisos con la firma ya verificada, pero quien firma es la red, no nosotros: un cuerpo raro
no puede tirar abajo la ruta que lo recibe.

Se corre en Linux, con Python 3.12 o más nuevo:

    uv run --group fuzz python fuzz/fuzz_webhooks.py -max_total_time=60
"""

import sys
from datetime import UTC, datetime

import atheris
from typing_extensions import override

with atheris.instrument_imports():
    from omnisocial.adapters.providers.meta.config import MetaConfig
    from omnisocial.adapters.providers.meta.webhooks import MetaWebhookParser
    from omnisocial.adapters.providers.telegram.webhooks import BOT_PARAM, TelegramWebhookParser
    from omnisocial.adapters.providers.tiktok.config import TikTokConfig
    from omnisocial.adapters.providers.tiktok.webhooks import TikTokWebhookParser
    from omnisocial.adapters.providers.whatsapp.config import WhatsAppConfig
    from omnisocial.adapters.providers.whatsapp.webhooks import WhatsAppWebhookParser
    from omnisocial.application.ports import Clock


class _RelojFijo(Clock):
    def __init__(self, ahora: datetime) -> None:
        self._ahora = ahora

    @override
    def now(self) -> datetime:
        return self._ahora


_SECRETO = "secreto"
_PARSERS = (
    MetaWebhookParser(MetaConfig(api_version="v24.0", app_id="app", app_secret=_SECRETO)),
    WhatsAppWebhookParser(WhatsAppConfig(app_id="app", app_secret=_SECRETO)),
    TikTokWebhookParser(
        TikTokConfig(client_key="clave", client_secret=_SECRETO), _RelojFijo(datetime(2026, 1, 1, tzinfo=UTC))
    ),
    TelegramWebhookParser(_SECRETO),
)
# Telegram no dice de qué bot es el aviso: llega en la URL.
_QUERY = {BOT_PARAM: "1"}


def probar(data: bytes) -> None:
    for parser in _PARSERS:
        parser.parse(data, query=_QUERY)


if __name__ == "__main__":
    atheris.Setup(sys.argv, probar)
    atheris.Fuzz()
