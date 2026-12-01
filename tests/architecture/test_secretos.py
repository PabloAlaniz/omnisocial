"""Un secreto no se muestra: ninguna clase de datos del paquete lo pone en su `repr`.

El `repr` termina en lugares que nadie revisa: un registro, una traza, las variables locales que guarda un
servicio de errores cuando algo falla. Un token, una clave o la URL de una subida que se guarde como texto
va con `field(repr=False)`. Lo que no es texto (un `Token`, que ya esconde sus valores, o un caso de uso)
puede mostrarse.
"""

from __future__ import annotations

import dataclasses
import importlib
import pkgutil
import re

import omnisocial

_SECRET = re.compile(r"(?:^|_)(?:secret|password|token|session|api_key)(?:$|_)")
"""Los nombres de campo que delatan un secreto."""
_NOT_SECRET = re.compile(r"_(?:param|url|kind)$")
"""El nombre de un parámetro, una dirección o una clase de token: hablan del secreto, no lo son."""
_TEXT = {"str", "str | None", "bytes", "bytes | None"}
"""Un secreto se filtra cuando se guarda como texto."""


def _dataclasses() -> list[type]:
    found = []
    for module in pkgutil.walk_packages(omnisocial.__path__, "omnisocial."):
        loaded = importlib.import_module(module.name)
        found += [
            value
            for value in vars(loaded).values()
            if isinstance(value, type)
            and dataclasses.is_dataclass(value)
            and value.__module__ == loaded.__name__
        ]
    return found


def test_hay_clases_para_revisar() -> None:
    assert len(_dataclasses()) > 100


def test_ningun_secreto_se_muestra_en_un_repr() -> None:
    shown = [
        f"{cls.__module__}.{cls.__qualname__}.{field.name}"
        for cls in _dataclasses()
        for field in dataclasses.fields(cls)
        if field.repr
        and _SECRET.search(field.name)
        and not _NOT_SECRET.search(field.name)
        and str(field.type) in _TEXT
    ]
    assert shown == []
