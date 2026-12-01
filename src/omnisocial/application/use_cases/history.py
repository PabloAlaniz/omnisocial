"""Guardar y leer la historia de las métricas de un activo.

La red guarda poco hacia atrás; la app guarda una foto por día. La librería no decide cuándo: quien llama
(un cron diario, en general) pone el reloj y dice qué días guardar.

La historia es de la identidad del activo en la red (`HistoryKey`), no del id que le dio la librería. Si la
conexión se borra y se vuelve a crear, la historia sigue; y dos conexiones que administran el mismo activo
la comparten. Es a propósito: los números son del activo, no de quién lo conectó.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from datetime import UTC, date, tzinfo

from omnisocial.application.ports import AssetRepository, Clock, MetricHistory
from omnisocial.application.registry import ProviderRegistry
from omnisocial.application.results import Done, InsightsRead, Refusal, Refused
from omnisocial.application.use_cases.operations import ListPosts, ReadInsights
from omnisocial.domain.asset import Asset
from omnisocial.domain.content import Post
from omnisocial.domain.history import DailySeries, DailyValue, HistoryKey, day_of, day_window
from omnisocial.domain.metrics import CanonicalMetric, Period, select_metrics
from omnisocial.domain.window import TimeWindow


@dataclass(frozen=True, slots=True)
class RecordedInsights:
    """Lo que se guardó al leer las métricas de la red."""

    values: int
    """Cuántos valores se guardaron."""
    days: tuple[date, ...]
    """Los días que quedaron con algún valor, en orden."""
    unresolved: tuple[CanonicalMetric, ...]
    """Métricas comunes sin traducción para ese activo: no se pidieron."""
    empty: tuple[str, ...]
    """Métricas pedidas (con su nombre en la red) que no trajeron ningún punto en esos días."""


class _History:
    """Lo común a los casos de uso de la historia: encontrar el activo, sin pedir un token."""

    def __init__(self, *, assets: AssetRepository, history: MetricHistory) -> None:
        self._assets = assets
        self._history = history

    async def _asset(self, asset_id: str) -> Asset | Refused:
        asset = await self._assets.get(asset_id)
        return asset if asset is not None else Refused(Refusal.NOT_FOUND)


class RecordValues(_History):
    """Guarda valores que la app consiguió por otro lado (los contadores de un perfil, por ejemplo)."""

    def __init__(self, *, assets: AssetRepository, history: MetricHistory, clock: Clock) -> None:
        super().__init__(assets=assets, history=history)
        self._clock = clock

    async def execute(self, asset_id: str, values: Sequence[DailyValue]) -> Done[int] | Refused:
        """Devuelve cuántos valores guardó. Un valor que ya estaba para ese día se pisa."""
        asset = await self._asset(asset_id)
        if isinstance(asset, Refused):
            return asset
        await self._history.record(HistoryKey.of(asset), values, recorded_at=self._clock.now())
        return Done(len(values))


class RecordInsights(_History):
    """Lee las métricas diarias de la red y guarda un valor por métrica y por día.

    Los días son los de la red: cada una los cierra en su zona horaria (Meta, en la del Pacífico). Los
    nombres comunes se guardan con el nombre propio de la red que resolvió el catálogo.
    """

    def __init__(
        self,
        *,
        assets: AssetRepository,
        history: MetricHistory,
        clock: Clock,
        registry: ProviderRegistry,
        insights: ReadInsights,
    ) -> None:
        super().__init__(assets=assets, history=history)
        self._clock = clock
        self._registry = registry
        self._insights = insights

    async def execute(
        self, asset_id: str, *, metrics: Sequence[str | CanonicalMetric], since: date, until: date
    ) -> Done[RecordedInsights] | Refused:
        """Guarda los días de `since` a `until`, los dos incluidos."""
        asset = await self._asset(asset_id)
        if isinstance(asset, Refused):
            return asset
        read = await self._insights.execute(
            asset_id,
            metrics=metrics,
            period=Period.DAY,
            window=day_window(since, until, self._zone(asset)),
        )
        if isinstance(read, Refused):
            return read
        values = list(_daily_values(read, since, until))
        await self._history.record(HistoryKey.of(asset), values, recorded_at=self._clock.now())
        recorded = {v.metric for v in values}
        return Done(
            RecordedInsights(
                values=len(values),
                days=tuple(sorted({v.day for v in values})),
                unresolved=tuple(read.unresolved),
                empty=tuple(name for name in self._asked(asset, metrics) if name not in recorded),
            )
        )

    def _asked(self, asset: Asset, metrics: Sequence[str | CanonicalMetric]) -> tuple[str, ...]:
        """Las métricas pedidas con su nombre en la red, como las pidió la lectura."""
        reader = self._registry.get(asset.provider).require_insights()
        selection = select_metrics(
            metrics, catalog=reader.catalog, asset_kind=asset.kind, version=reader.api_version
        )
        return selection.native

    def _zone(self, asset: Asset) -> tzinfo:
        """La zona en que la red cierra los días. Sin métricas, cualquiera: la lectura se va a negar."""
        reader = self._registry.get(asset.provider).insights
        return reader.day_zone if reader is not None else UTC


def _daily_values(read: InsightsRead, since: date, until: date) -> Iterator[DailyValue]:
    for series in read.series:
        for point in series.points:
            if point.end_time is None:
                continue
            day = day_of(point.end_time, read.day_zone)
            if since <= day <= until:
                yield DailyValue(day, series.name, point.value)


_COUNTERS = {
    "likes": "like_count",
    "comments": "comment_count",
    "shares": "share_count",
    "views": "view_count",
}
"""El nombre con que se guarda cada contador de una publicación."""


def _post_values(post: Post, day: date) -> Iterator[DailyValue]:
    for metric, attribute in _COUNTERS.items():
        count = getattr(post, attribute)
        if count is not None:
            yield DailyValue(day, metric, float(count), post.external_id)


class RecordPosts(_History):
    """Guarda los contadores de cada publicación del activo, como valores de ese día.

    Cada publicación es un objeto del activo (`subject` = su id en la red). Se guardan `likes`, `comments`,
    `shares` y `views`, solo los que la red informó.
    """

    def __init__(
        self, *, assets: AssetRepository, history: MetricHistory, clock: Clock, posts: ListPosts
    ) -> None:
        super().__init__(assets=assets, history=history)
        self._clock = clock
        self._posts = posts

    async def execute(
        self, asset_id: str, *, day: date, window: TimeWindow, limit: int | None = None
    ) -> Done[int] | Refused:
        """Devuelve cuántas publicaciones leyó."""
        asset = await self._asset(asset_id)
        if isinstance(asset, Refused):
            return asset
        listed = await self._posts.execute(asset_id, window=window, limit=limit)
        if isinstance(listed, Refused):
            return listed
        values = [value for post in listed.value for value in _post_values(post, day)]
        await self._history.record(HistoryKey.of(asset), values, recorded_at=self._clock.now())
        return Done(len(listed.value))


class ReadHistory(_History):
    """Lee lo guardado. No llama a la red ni necesita que la conexión siga sana."""

    async def execute(
        self,
        asset_id: str,
        *,
        metrics: Sequence[str],
        since: date,
        until: date,
        subject: str | None = "",
    ) -> Done[Sequence[DailySeries]] | Refused:
        """Las series de `since` a `until`, los dos incluidos, por el nombre con que se guardaron.

        `metrics` vacío trae todas. `subject` vacío trae las del activo; `None`, las de todos sus objetos.
        """
        asset = await self._asset(asset_id)
        if isinstance(asset, Refused):
            return asset
        found = await self._history.read(
            HistoryKey.of(asset), metrics=metrics, since=since, until=until, subject=subject
        )
        return Done(found)

    async def last_day(self, asset_id: str, *, subject: str = "") -> Done[date | None] | Refused:
        """El último día guardado: desde dónde seguir. `None` si no hay nada."""
        asset = await self._asset(asset_id)
        if isinstance(asset, Refused):
            return asset
        return Done(await self._history.last_day(HistoryKey.of(asset), subject=subject))
