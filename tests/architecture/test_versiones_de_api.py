"""La versión de la API de cada red se escribe en un solo lugar: `API_VERSION`, en su `config.py`.

Ver `docs/adr/0017-version-de-api-en-un-solo-lugar.md`.
"""

from __future__ import annotations

import ast
import importlib
import pkgutil
import re
import sys
from pathlib import Path

import pytest

from omnisocial.adapters import providers
from omnisocial.instagram import SPEC as INSTAGRAM_SPEC
from omnisocial.instagram import InstagramConfig
from omnisocial.linkedin import SPEC as LINKEDIN_SPEC
from omnisocial.linkedin import LinkedInConfig
from omnisocial.meta import SPEC as META_SPEC
from omnisocial.meta import MetaConfig

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import matriz  # noqa: E402  # los scripts viven fuera del paquete

PROVIDERS = Path(providers.__file__).parent
NETWORKS = sorted(m.name for m in pkgutil.iter_modules(providers.__path__) if m.ispkg)

VERSIONED_URL = re.compile(r"://[^\s\"']*/v\d")
"""Una URL con la versión adentro: `https://api.red.com/v3`."""


def _literals(tree: ast.AST) -> list[tuple[int, str]]:
    """Los textos escritos a mano en un módulo, también los tramos fijos de un f-string. El changelog de un
    `ApiPin` queda afuera: es documentación, no una llamada."""
    changelogs = {
        id(node.value) for node in ast.walk(tree) if isinstance(node, ast.keyword) and node.arg == "changelog"
    }
    return [
        (node.lineno, node.value)
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in changelogs
    ]


@pytest.mark.parametrize("network", NETWORKS)
def test_cada_red_declara_su_version_en_la_config(network: str) -> None:
    config = importlib.import_module(f"{providers.__name__}.{network}.config")
    version = getattr(config, "API_VERSION", None)
    assert isinstance(version, str), f"`{network}/config.py` no declara `API_VERSION`."
    assert version.strip()


def test_toda_red_dice_contra_que_version_esta_escrita() -> None:
    sin_version = [spec.name for spec in matriz.specs() if spec.api is None]
    assert sin_version == [], f"Sin `ApiPin`: {', '.join(sin_version)}."


@pytest.mark.parametrize("network", NETWORKS)
def test_el_api_pin_lee_la_constante(network: str) -> None:
    tree = ast.parse((PROVIDERS / network / "spec.py").read_text(encoding="utf-8"))
    pins = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "ApiPin"
    ]
    assert pins, f"`{network}/spec.py` no tiene `ApiPin`."
    for pin in pins:
        assert pin.args, f"`{network}/spec.py:{pin.lineno}`: la versión va primera en `ApiPin`."
        assert not isinstance(pin.args[0], ast.Constant), (
            f"`{network}/spec.py:{pin.lineno}` escribe la versión a mano: va `API_VERSION`, de la config."
        )


def test_ninguna_url_con_version_fuera_de_la_config() -> None:
    found = [
        f"{path.relative_to(PROVIDERS)}:{line}: {text}"
        for path in sorted(PROVIDERS.rglob("*.py"))
        if path.name != "config.py"
        for line, text in _literals(ast.parse(path.read_text(encoding="utf-8")))
        if VERSIONED_URL.search(text)
    ]
    assert found == [], "Versiones escritas fuera de `config.py`:\n" + "\n".join(found)


def test_meta_y_whatsapp_van_contra_la_misma_graph_api() -> None:
    """Las dos hablan con `graph.facebook.com`. No se importan entre sí: lo compara esta prueba."""
    meta = importlib.import_module(f"{providers.__name__}.meta.config")
    whatsapp = importlib.import_module(f"{providers.__name__}.whatsapp.config")
    assert meta.API_VERSION == whatsapp.API_VERSION


def test_la_prueba_encuentra_una_url_con_version() -> None:
    tree = ast.parse(
        'BASE = "https://api.red.com/v3"\nRUTA = f"{BASE}/me"\nOTRA = "api/v1/statuses"\n'
        'PIN = ApiPin(API_VERSION, changelog="https://red.com/docs/v3/cambios")'
    )
    assert [text for _, text in _literals(tree) if VERSIONED_URL.search(text)] == ["https://api.red.com/v3"]


def test_la_configuracion_usa_por_defecto_la_version_probada() -> None:
    assert META_SPEC.api is not None
    assert INSTAGRAM_SPEC.api is not None
    assert LINKEDIN_SPEC.api is not None
    assert MetaConfig().api_version == META_SPEC.api.version
    assert InstagramConfig(client_id="app", client_secret="secreto").api_version == INSTAGRAM_SPEC.api.version
    assert LinkedInConfig(client_id="app", client_secret="secreto").api_version == LINKEDIN_SPEC.api.version
