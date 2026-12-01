"""Traducción de los nombres comunes de métricas a los de Meta.

Meta da de baja y renombra métricas seguido. Este catálogo cubre lo más usado y se puede reemplazar por
uno propio (`MetaConfig` + `meta_provider(..., catalog=...)`). Antes de depender de una entrada, conviene
confirmarla contra la referencia de la versión que se usa. Ver `docs/meta.md`.
"""

from __future__ import annotations

from omnisocial.adapters.providers.meta.config import FACEBOOK_PAGE, INSTAGRAM_ACCOUNT
from omnisocial.domain.metrics import CanonicalMetric, CatalogEntry, MetricCatalog

DEFAULT_CATALOG = MetricCatalog(
    (
        # Páginas de Facebook. Meta dio de baja `page_impressions` (15 de noviembre de 2025) y
        # `page_impressions_unique` (junio de 2026, en todas las versiones): el alcance y las impresiones
        # salen de las vistas de contenido. No se comparan uno a uno con los números viejos.
        # VIEWS e IMPRESSIONS son la misma métrica; va primero VIEWS, que es como la llama Meta, y con ese
        # nombre común vuelve la serie. Las visitas a la página (`page_views_total`) se piden por su nombre.
        CatalogEntry(FACEBOOK_PAGE, CanonicalMetric.FOLLOWERS, "page_follows"),
        CatalogEntry(FACEBOOK_PAGE, CanonicalMetric.REACH, "page_total_media_view_unique"),
        CatalogEntry(FACEBOOK_PAGE, CanonicalMetric.VIEWS, "page_media_view"),
        CatalogEntry(FACEBOOK_PAGE, CanonicalMetric.IMPRESSIONS, "page_media_view"),
        CatalogEntry(FACEBOOK_PAGE, CanonicalMetric.ENGAGEMENTS, "page_post_engagements"),
        # Cuentas de Instagram. `follower_count` son seguidores nuevos por día, no el total, así que no
        # se traduce a FOLLOWERS: se pide por su nombre propio.
        CatalogEntry(INSTAGRAM_ACCOUNT, CanonicalMetric.REACH, "reach"),
        CatalogEntry(INSTAGRAM_ACCOUNT, CanonicalMetric.IMPRESSIONS, "impressions", until="v22.0"),
        CatalogEntry(INSTAGRAM_ACCOUNT, CanonicalMetric.VIEWS, "views", since="v22.0"),
        CatalogEntry(INSTAGRAM_ACCOUNT, CanonicalMetric.ENGAGEMENTS, "total_interactions"),
    )
)

INSTAGRAM_TOTAL_VALUE_METRICS = frozenset(
    {
        "views",
        "accounts_engaged",
        "total_interactions",
        "likes",
        "comments",
        "shares",
        "saves",
        "replies",
        "profile_links_taps",
        "follows_and_unfollows",
    }
)
"""Métricas de cuenta de Instagram que solo existen como total del período (`metric_type=total_value`)."""
