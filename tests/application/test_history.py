from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from omnisocial.adapters.stores.memory import InMemoryMetricHistory
from omnisocial.application.results import AuthorizationStarted, Connected, Done, Refusal, Refused
from omnisocial.application.use_cases.history import RecordedInsights
from omnisocial.domain.authorization import Purpose
from omnisocial.domain.content import Post
from omnisocial.domain.history import DailySeries, DailyValue
from omnisocial.domain.metrics import CanonicalMetric, MetricPoint, MetricSeries, Period
from omnisocial.domain.provider import Capability
from omnisocial.domain.window import TimeWindow
from tests.application.conftest import World, build_world
from tests.fakes import NOW, FakeNetwork

PACIFIC = ZoneInfo("America/Los_Angeles")
D20, D21, D22 = date(2026, 11, 20), date(2026, 11, 21), date(2026, 11, 22)


async def _page_id(world: World, owner: str = "c") -> str:
    started = await world.social.start_authorization.execute("falsa", purpose=Purpose.CONNECT, owner=owner)
    assert isinstance(started, AuthorizationStarted)
    result = await world.social.complete_authorization.execute(state=started.state, code="abc")
    assert isinstance(result, Connected)
    return result.assets[0].id


def _pacific_network() -> FakeNetwork:
    network = FakeNetwork()
    network.insights.day_zone = PACIFIC
    network.insights.found = [
        MetricSeries(
            "alcance_unico",
            Period.DAY,
            (
                MetricPoint(datetime(2026, 11, 21, 8, tzinfo=UTC), 5),  # cierra el 20 en el Pacífico
                MetricPoint(datetime(2026, 11, 22, 8, tzinfo=UTC), 6),
                MetricPoint(datetime(2026, 11, 23, 8, tzinfo=UTC), 7),  # el 22: fuera de lo pedido
                MetricPoint(None, 8),
            ),
        )
    ]
    return network


async def test_guarda_un_valor_por_dia_en_la_zona_de_la_red() -> None:
    world = build_world(_pacific_network())
    page = await _page_id(world)
    result = await world.social.record_insights.execute(
        page, metrics=[CanonicalMetric.REACH, "propia", CanonicalMetric.VIEWS], since=D20, until=D21
    )
    assert result == Done(
        RecordedInsights(values=2, days=(D20, D21), unresolved=(CanonicalMetric.VIEWS,), empty=("propia",))
    )
    # Se pidieron los días enteros del Pacífico, con el nombre propio de la red.
    assert world.network.insights.requested == [("alcance_unico", "propia")]
    assert world.network.insights.windows == [
        TimeWindow(datetime(2026, 11, 20, 8, tzinfo=UTC), datetime(2026, 11, 22, 8, tzinfo=UTC))
    ]
    stored = await world.social.read_history.execute(page, metrics=["alcance_unico"], since=D20, until=D22)
    assert stored == Done((DailySeries("alcance_unico", "", ((D20, 5), (D21, 6))),))
    assert await world.social.read_history.last_day(page) == Done(D21)


async def test_guardar_metricas_respeta_las_negativas() -> None:
    world = build_world(only=frozenset({Capability.LOGIN, Capability.ASSETS}))
    page = await _page_id(world)
    assert await world.social.record_insights.execute(page, metrics=["x"], since=D20, until=D21) == Refused(
        Refusal.NOT_SUPPORTED, capability=Capability.INSIGHTS
    )
    assert await world.social.record_posts.execute(page, day=D20, window=TimeWindow()) == Refused(
        Refusal.NOT_SUPPORTED, capability=Capability.CONTENT
    )


async def test_guarda_valores_que_la_app_consiguio_por_otro_lado(world: World) -> None:
    page = await _page_id(world)
    values = [DailyValue(D20, "seguidores", 100), DailyValue(D21, "seguidores", 104)]
    assert await world.social.record_values.execute(page, values) == Done(2)
    assert await world.social.record_values.execute(page, [DailyValue(D21, "seguidores", 105)]) == Done(1)
    assert await world.social.read_history.execute(page, metrics=[], since=D20, until=D21) == Done(
        (DailySeries("seguidores", "", ((D20, 100), (D21, 105))),)
    )


async def test_guarda_los_contadores_de_cada_publicacion() -> None:
    network = FakeNetwork()
    network.content.found = [
        Post("post-1", "pag-1", NOW, like_count=3, comment_count=None, share_count=1),
        Post("post-2", "pag-1", NOW, view_count=40),
        Post("post-3", "pag-1", NOW),
    ]
    world = build_world(network)
    page = await _page_id(world)
    window = TimeWindow(NOW - timedelta(days=7), NOW)
    assert await world.social.record_posts.execute(page, day=D22, window=window, limit=10) == Done(3)
    found = await world.social.read_history.execute(page, metrics=[], since=D22, until=D22, subject=None)
    assert found == Done(
        (
            DailySeries("likes", "post-1", ((D22, 3),)),
            DailySeries("shares", "post-1", ((D22, 1),)),
            DailySeries("views", "post-2", ((D22, 40),)),
        )
    )
    # Lo del activo y lo de cada publicación se guardan aparte.
    assert await world.social.read_history.last_day(page) == Done(None)
    assert await world.social.read_history.last_day(page, subject="post-2") == Done(D22)


async def test_la_historia_sigue_aunque_la_conexion_sea_otra() -> None:
    history = InMemoryMetricHistory()
    world = build_world(history=history)
    first = await _page_id(world, owner="uno")
    second = await _page_id(world, owner="dos")
    assert first != second
    await world.social.record_values.execute(first, [DailyValue(D20, "seguidores", 7)])
    assert await world.social.read_history.execute(second, metrics=[], since=D20, until=D20) == Done(
        (DailySeries("seguidores", "", ((D20, 7),)),)
    )


async def test_un_activo_que_no_existe(world: World) -> None:
    missing = Refused(Refusal.NOT_FOUND)
    social = world.social
    assert await social.record_insights.execute("nada", metrics=["x"], since=D20, until=D21) == missing
    assert await social.record_values.execute("nada", []) == missing
    assert await social.record_posts.execute("nada", day=D20, window=TimeWindow()) == missing
    assert await social.read_history.execute("nada", metrics=[], since=D20, until=D21) == missing
    assert await social.read_history.last_day("nada") == missing
