"""Fuzzing del `signed_request` de Meta: se decodifica o se rechaza con `InvalidSignedRequest`.

Se prueba de dos formas: el texto tal como llega (casi siempre sin la forma `<firma>.<datos>`), y los
mismos bytes como datos bien firmados, para pasar la firma y llegar a lo que se decodifica después.

Se corre en Linux, con Python 3.12 o más nuevo:

    uv run --group fuzz python fuzz/fuzz_signed_request.py -max_total_time=60
"""

import base64
import contextlib
import hashlib
import hmac
import sys

import atheris

with atheris.instrument_imports():
    from omnisocial.adapters.providers.meta.deletion import InvalidSignedRequest, parse_signed_request

_SECRETO = "secreto"


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def _firmado(datos: bytes) -> str:
    encoded = _b64(datos)
    return f"{_b64(hmac.new(_SECRETO.encode(), encoded.encode(), hashlib.sha256).digest())}.{encoded}"


def probar(data: bytes) -> None:
    for signed_request in (data.decode("utf-8", "replace"), _firmado(data)):
        with contextlib.suppress(InvalidSignedRequest):
            parse_signed_request(signed_request, [_SECRETO])


if __name__ == "__main__":
    atheris.Setup(sys.argv, probar)
    atheris.Fuzz()
