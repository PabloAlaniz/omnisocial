"""Recorrer por páginas: se corta sin cursor, con un cursor repetido o en el tope."""

from __future__ import annotations

from omnisocial.adapters.http.paging import MAX_PAGES, follow


class _Api:
    """Una API falsa: cada cursor lleva a una página y al cursor siguiente."""

    def __init__(self, links: dict[str | None, str | None]) -> None:
        self.links = links
        self.asked: list[str | None] = []

    async def fetch(self, cursor: str | None) -> tuple[str, str | None]:
        self.asked.append(cursor)
        return f"página {cursor}", self.links[cursor]


async def _pages(api: _Api, max_pages: int = MAX_PAGES) -> list[str]:
    return [page async for page in follow(api.fetch, max_pages=max_pages)]


async def test_se_sigue_hasta_que_no_hay_cursor() -> None:
    api = _Api({None: "a", "a": "b", "b": None})
    assert await _pages(api) == ["página None", "página a", "página b"]


async def test_un_cursor_que_se_repite_corta_el_recorrido() -> None:
    """Una API que devuelve siempre la misma marca dejaría el recorrido pidiendo para siempre."""
    api = _Api({None: "a", "a": "a"})
    assert await _pages(api) == ["página None", "página a"]


async def test_volver_a_un_cursor_ya_visto_tambien_corta() -> None:
    api = _Api({None: "a", "a": "b", "b": "a"})
    assert await _pages(api) == ["página None", "página a", "página b"]


async def test_el_tope_corta_un_recorrido_que_no_termina() -> None:
    links: dict[str | None, str | None] = {None: "0", **{str(n): str(n + 1) for n in range(100)}}
    api = _Api(links)
    assert len(await _pages(api, max_pages=5)) == 5
    assert len(api.asked) == 5


async def test_el_primer_cursor_cuenta_como_usado() -> None:
    api = _Api({"a": "b", "b": "a"})
    assert [page async for page in follow(api.fetch, first="a")] == ["página a", "página b"]


async def test_quien_recorre_puede_cortar_antes() -> None:
    api = _Api({None: "a", "a": "b", "b": None})
    async for _ in follow(api.fetch):
        break
    assert api.asked == [None]
