"""Historia de métricas: una foto por día que guarda la app, porque las redes casi no guardan historia.

Las redes devuelven poco tiempo hacia atrás (los seguidores de los últimos 30 días, por ejemplo) y dan de
baja métricas sin conservar lo viejo. Quien quiera la historia la tiene que ir guardando: un valor por
métrica y por día.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, tzinfo
from itertools import groupby

from omnisocial.domain.asset import Asset
from omnisocial.domain.window import TimeWindow

_ONE_DAY = timedelta(days=1)
_JUST_BEFORE = timedelta(microseconds=1)


@dataclass(frozen=True, slots=True)
class HistoryKey:
    """De qué activo es una historia, por su identidad en la red y no por el id que le dio la librería.

    Si la conexión se borra y se vuelve a crear, el activo nuevo tiene otro id pero la misma identidad, y la
    historia sigue. Por lo mismo, dos conexiones que administran el mismo activo comparten su historia.
    """

    provider: str
    kind: str
    external_id: str

    @classmethod
    def of(cls, asset: Asset) -> HistoryKey:
        return cls(str(asset.provider), asset.kind, asset.external_id)


@dataclass(frozen=True, slots=True)
class DailyValue:
    """El valor de una métrica en un día."""

    day: date
    metric: str
    """El nombre propio de la red (`page_follows`, `reach`…) o uno que elija la app."""
    value: float
    subject: str = ""
    """De qué es el valor. Vacío: del activo. Si no, el id en la red de algo del activo (una publicación)."""


@dataclass(frozen=True, slots=True)
class DailySeries:
    """Los valores guardados de una métrica, ordenados por día."""

    metric: str
    subject: str
    points: tuple[tuple[date, float], ...]


def day_of(end_time: datetime, zone: tzinfo) -> date:
    """El día que cierra un punto diario, en la zona donde la red cierra los días.

    Un punto que termina a las 00:00 del día X+1 es del día X.
    """
    if end_time.tzinfo is None:
        raise ValueError("La hora de un punto tiene que traer zona horaria.")
    return (end_time.astimezone(zone) - _JUST_BEFORE).date()


def day_start(day: date, zone: tzinfo) -> datetime:
    """La medianoche con que empieza ese día en esa zona."""
    return datetime.combine(day, time(), tzinfo=zone)


def day_window(since: date, until: date, zone: tzinfo) -> TimeWindow:
    """Los días de `since` a `until`, los dos incluidos: de las 00:00 del primero a las 00:00 del siguiente
    al último."""
    if since > until:
        raise ValueError("La ventana empieza después de terminar.")
    return TimeWindow(day_start(since, zone), day_start(until + _ONE_DAY, zone))


def days_touched(window: TimeWindow, zone: tzinfo) -> tuple[date, ...]:
    """Los días de esa zona que toca la ventana. Necesita los dos extremos."""
    if window.since is None or window.until is None:
        raise ValueError("Para saber qué días toca una ventana hacen falta los dos extremos.")
    first = window.since.astimezone(zone).date()
    last = day_of(window.until, zone)
    return tuple(first + timedelta(days=n) for n in range((last - first).days + 1))


def as_series(values: Iterable[DailyValue]) -> tuple[DailySeries, ...]:
    """Agrupa valores sueltos en series, ordenadas por métrica y por objeto, y cada una por día."""
    ordered = sorted(values, key=lambda v: (v.metric, v.subject, v.day))
    return tuple(
        DailySeries(metric, subject, tuple((v.day, v.value) for v in group))
        for (metric, subject), group in groupby(ordered, key=lambda v: (v.metric, v.subject))
    )
