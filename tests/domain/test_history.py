from datetime import UTC, date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

from omnisocial.domain.asset import Asset
from omnisocial.domain.history import (
    DailySeries,
    DailyValue,
    HistoryKey,
    as_series,
    day_of,
    day_start,
    day_window,
    days_touched,
)
from omnisocial.domain.provider import ProviderId
from omnisocial.domain.window import TimeWindow

PACIFIC = ZoneInfo("America/Los_Angeles")


def test_la_clave_es_la_identidad_en_la_red_y_no_el_id_del_activo() -> None:
    first = Asset("a1", "c1", ProviderId("meta"), "dueño", "facebook_page", "p1")
    again = Asset("a9", "c7", ProviderId("meta"), "otro", "facebook_page", "p1")
    assert HistoryKey.of(first) == HistoryKey.of(again) == HistoryKey("meta", "facebook_page", "p1")


def test_un_punto_que_cierra_a_medianoche_es_del_dia_anterior() -> None:
    assert day_of(datetime(2026, 11, 24, tzinfo=UTC), UTC) == date(2026, 11, 23)
    assert day_of(datetime(2026, 11, 23, 12, tzinfo=UTC), UTC) == date(2026, 11, 23)


def test_el_dia_se_cuenta_en_la_zona_de_la_red() -> None:
    # Meta cierra los días en el Pacífico: 07:00 UTC en verano, 08:00 UTC en invierno.
    assert day_of(datetime(2026, 8, 2, 7, tzinfo=UTC), PACIFIC) == date(2026, 8, 1)
    assert day_of(datetime(2026, 11, 23, 8, tzinfo=UTC), PACIFIC) == date(2026, 11, 22)
    # En UTC, ese mismo punto sería del 23.
    assert day_of(datetime(2026, 11, 23, 8, tzinfo=UTC), UTC) == date(2026, 11, 23)


def test_un_punto_sin_zona_no_se_puede_ubicar() -> None:
    with pytest.raises(ValueError, match="zona"):
        day_of(datetime(2026, 11, 23), UTC)  # noqa: DTZ001  # es justo lo que se prueba


def test_la_ventana_de_dias_va_de_medianoche_a_medianoche_en_la_zona() -> None:
    window = day_window(date(2026, 11, 1), date(2026, 11, 3), PACIFIC)
    assert window.since == datetime(2026, 11, 1, 7, tzinfo=UTC)  # todavía horario de verano
    assert window.until == datetime(2026, 11, 4, 8, tzinfo=UTC)
    assert day_start(date(2026, 11, 1), UTC) == datetime(2026, 11, 1, tzinfo=UTC)


def test_una_ventana_de_dias_al_reves_es_un_error() -> None:
    with pytest.raises(ValueError, match="después"):
        day_window(date(2026, 11, 3), date(2026, 11, 1), UTC)


def test_los_dias_que_toca_una_ventana() -> None:
    minus_three = timezone(timedelta(hours=-3))
    window = TimeWindow(datetime(2026, 11, 1, 12, tzinfo=UTC), datetime(2026, 11, 3, 3, tzinfo=UTC))
    assert days_touched(window, UTC) == (date(2026, 11, 1), date(2026, 11, 2), date(2026, 11, 3))
    # A las 03:00 UTC del 3 en UTC-3 es medianoche: el 3 no se toca.
    assert days_touched(window, minus_three) == (date(2026, 11, 1), date(2026, 11, 2))
    with pytest.raises(ValueError, match="extremos"):
        days_touched(TimeWindow(), UTC)


def test_agrupa_valores_en_series_ordenadas() -> None:
    values = [
        DailyValue(date(2026, 11, 2), "seguidores", 12),
        DailyValue(date(2026, 11, 1), "seguidores", 10),
        DailyValue(date(2026, 11, 1), "likes", 3, subject="post-1"),
        DailyValue(date(2026, 11, 1), "alcance", 7),
    ]
    assert as_series(values) == (
        DailySeries("alcance", "", ((date(2026, 11, 1), 7),)),
        DailySeries("likes", "post-1", ((date(2026, 11, 1), 3),)),
        DailySeries("seguidores", "", ((date(2026, 11, 1), 10), (date(2026, 11, 2), 12))),
    )
    assert as_series([]) == ()
