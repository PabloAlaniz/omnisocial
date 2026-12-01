"""Recorrer una lista por páginas sin quedar dando vueltas.

Cada red pagina a su modo (un cursor, una marca, el id del último, un desplazamiento, la URL siguiente),
pero corta por las mismas razones. Una API que devuelve siempre la misma marca, o que vuelve a una ya
vista, dejaría el recorrido pidiendo para siempre: gasta la cuota y no termina nunca.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable, Hashable
from typing import TypeVar

C = TypeVar("C", bound=Hashable)
T = TypeVar("T")

MAX_PAGES = 1000
"""El tope de una red que no fija el suyo. Con 50 o 100 elementos por página alcanza para decenas de miles:
no corta un recorrido de verdad, corta uno que no termina."""

Fetch = Callable[[C | None], Awaitable[tuple[T, C | None]]]
"""Pide la página de un cursor (`None`, la primera) y devuelve su contenido y el cursor de la siguiente
(`None` si no hay otra)."""


async def follow(
    fetch: Fetch[C, T], *, first: C | None = None, max_pages: int = MAX_PAGES
) -> AsyncIterator[T]:
    """Las páginas, una por una, mientras la red dé un cursor que no se usó.

    Corta cuando no hay cursor, cuando se repite uno ya usado o al llegar a `max_pages`. Quien recorre
    puede cortar antes: al tener lo que buscaba, no se pide la página siguiente.
    """
    used: set[C] = set() if first is None else {first}
    cursor = first
    for _ in range(max_pages):
        page, following = await fetch(cursor)
        yield page
        if following is None or following in used:
            return
        used.add(following)
        cursor = following
