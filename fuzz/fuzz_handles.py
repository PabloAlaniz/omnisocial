"""Fuzzing de `parse_handle`: lo que alguien pega como cuenta da un `Handle` o `None`, nunca una excepción.

Se corre en Linux, con Python 3.12 o más nuevo:

    uv run --group fuzz python fuzz/fuzz_handles.py -max_total_time=60
"""

import sys

import atheris

with atheris.instrument_imports():
    from omnisocial.domain.handles import Network, parse_handle

_NETWORKS = list(Network)


def probar(data: bytes) -> None:
    provider = atheris.FuzzedDataProvider(data)
    network = provider.PickValueInList(_NETWORKS)
    parse_handle(network, provider.ConsumeUnicodeNoSurrogates(provider.remaining_bytes()))


if __name__ == "__main__":
    atheris.Setup(sys.argv, probar)
    atheris.Fuzz()
