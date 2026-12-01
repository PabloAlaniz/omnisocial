"""Leer respuestas de afuera sin confiar en su forma: lo mal formado vuelve vacío, nunca como excepción."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from omnisocial.adapters.http.payload import (
    as_count,
    as_dict,
    as_id,
    as_int,
    as_list,
    as_number,
    as_str,
    from_epoch,
    parse_iso,
)


def test_objetos_y_listas() -> None:
    assert as_dict({"a": 1}) == {"a": 1}
    assert as_dict(["a"]) == {}
    assert as_list([{"a": 1}, "b", None, {"c": 2}]) == [{"a": 1}, {"c": 2}]
    assert as_list({"a": 1}) == []


@pytest.mark.parametrize(
    ("value", "text", "identifier"),
    [("hola", "hola", "hola"), ("", None, None), (17, None, "17"), (True, None, None), (None, None, None)],
)
def test_textos_e_ids(value: object, text: str | None, identifier: str | None) -> None:
    assert (as_str(value), as_id(value)) == (text, identifier)


@pytest.mark.parametrize(
    ("value", "integer", "count"),
    [
        (7, 7, 7),
        ("42", None, 42),
        (True, None, None),
        (1.5, None, None),
        ("-3", None, None),
        # `isdigit` acepta "²", pero `int` no lo lee.
        ("²", None, None),
        ("mucho", None, None),
    ],
)
def test_enteros_y_contadores(value: object, integer: int | None, count: int | None) -> None:
    assert (as_int(value), as_count(value)) == (integer, count)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("2026-11-20T10:00:00Z", datetime(2026, 11, 20, 10, tzinfo=UTC)),
        ("2026-11-20T07:00:00-03:00", datetime(2026, 11, 20, 10, tzinfo=UTC)),
        ("2026-11-20T10:00:00", datetime(2026, 11, 20, 10, tzinfo=UTC)),
        ("2026-11-20", datetime(2026, 11, 20, tzinfo=UTC)),
        ("ayer", None),
        ("", None),
        (1795000000, None),
    ],
)
def test_fechas_iso_siempre_en_utc(value: object, expected: datetime | None) -> None:
    moment = parse_iso(value)
    assert moment == expected
    assert moment is None or moment.tzinfo is UTC


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (1795000000, datetime.fromtimestamp(1795000000, UTC)),
        (1795000000.5, datetime.fromtimestamp(1795000000.5, UTC)),
        # Un número que no cabe en una fecha no es una fecha.
        (10**20, None),
        (float("nan"), None),
        (True, None),
        ("1795000000", None),
        (None, None),
    ],
)
def test_segundos_desde_1970(value: object, expected: datetime | None) -> None:
    assert from_epoch(value) == expected


@pytest.mark.parametrize(
    ("value", "number"),
    [
        (3, 3.0),
        (2.5, 2.5),
        (True, None),
        ("4", None),
        # El JSON que decodifica Python acepta `Infinity` y `NaN`.
        (float("inf"), None),
        (float("-inf"), None),
        (float("nan"), None),
        (None, None),
    ],
)
def test_numeros_finitos(value: object, number: float | None) -> None:
    assert as_number(value) == number
