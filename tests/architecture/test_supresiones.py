"""Una supresión dice qué regla apaga y por qué, en el mismo comentario (ADR 0004).

Que diga la regla ya lo exigen ruff (`PGH`) y mypy (`ignore-without-code`). El porqué no lo exige ninguna
herramienta, y sin él no se distingue una excepción pensada de un atajo: quien la encuentra después no
sabe si puede sacarla. La forma es la regla, dos espacios y el motivo en otro comentario:

    TOKEN_URL = "https://red.ejemplo/token"  # noqa: S105  # es una URL

Antes de sumar una, conviene ver si se arregla: casi siempre alcanza con ponerle el tipo a un doble o a un
ayudante.
"""

from __future__ import annotations

import re
import tokenize
from collections.abc import Iterator
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
FOLDERS = ("src", "tests", "scripts", "fuzz")

_RULE = r"(?:noqa: [A-Z]+[0-9]+(?:, ?[A-Z]+[0-9]+)*|type: ignore\[[a-z-]+(?:, ?[a-z-]+)*\])"
_SUPPRESSION = re.compile(r"#\s*(?:noqa|type:\s*ignore)\b")
_EXPLAINED = re.compile(rf"# {_RULE}(?:  # {_RULE})*  # (?!noqa|type:)\S.{{2,}}")


def _suppressions() -> Iterator[tuple[str, str]]:
    """Cada comentario que apaga una regla, con el lugar donde está."""
    for folder in FOLDERS:
        for path in sorted((ROOT / folder).rglob("*.py")):
            # Leer los comentarios de un archivo es lento: solo los que nombran una supresión.
            if not _SUPPRESSION.search(path.read_text(encoding="utf-8")):
                continue
            with path.open("rb") as source:
                for token in tokenize.tokenize(source.readline):
                    if token.type == tokenize.COMMENT and _SUPPRESSION.search(token.string):
                        yield f"{path.relative_to(ROOT)}:{token.start[0]}", token.string


def test_hay_supresiones_para_revisar() -> None:
    assert len(list(_suppressions())) > 10


def test_cada_supresion_dice_por_que() -> None:
    unexplained = [
        f"{place}: {comment}" for place, comment in _suppressions() if not _EXPLAINED.fullmatch(comment)
    ]
    assert unexplained == []


@pytest.mark.parametrize(
    "comment",
    [
        "# noqa: S105  # es una URL",
        "# noqa: E402, S603  # el script vive fuera del paquete",
        "# type: ignore[arg-type]  # valores sueltos: mypy no ve el tipo de cada uno",
        "# type: ignore[method-assign, assignment]  # se reemplaza el método por un doble",
        "# type: ignore[arg-type]  # noqa: S105  # es el nombre del parámetro",
    ],
)
def test_una_supresion_con_su_regla_y_su_motivo_pasa(comment: str) -> None:
    assert _EXPLAINED.fullmatch(comment)


@pytest.mark.parametrize(
    "comment",
    [
        "# noqa",
        "# noqa: S105",
        "# type: ignore",
        "# type: ignore[arg-type]",
        "# noqa: S105 - es una URL",
        "# es una URL  # noqa: S105",
        "# type: ignore[arg-type]  # noqa: S105",
        "# noqa: S105  # .",
    ],
)
def test_una_supresion_sin_regla_o_sin_motivo_no_pasa(comment: str) -> None:
    assert not _EXPLAINED.fullmatch(comment)
