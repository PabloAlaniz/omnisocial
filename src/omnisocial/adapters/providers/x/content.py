"""Los posts propios de la cuenta, sin reposts. Las respuestas, solo si la configuración las pide."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from typing_extensions import override

from omnisocial.adapters.http.payload import as_dict, as_int, as_list, as_str, parse_iso
from omnisocial.adapters.providers.x.client import XClient, iso
from omnisocial.application.ports import ContentReader
from omnisocial.domain.asset import Asset
from omnisocial.domain.content import Post
from omnisocial.domain.token import Token
from omnisocial.domain.window import TimeWindow

POST_FIELDS = "created_at,public_metrics,conversation_id,attachments,referenced_tweets"
MEDIA_EXPANSION = "attachments.media_keys"
MEDIA_FIELDS = "type,url,preview_image_url"

EXTRA_COUNTERS = ("quote_count", "bookmark_count")
"""Los contadores de X que no tienen lugar propio en `Post`: van en `metrics`, con su nombre en la red."""

KINDS = {"replied_to": "reply", "quoted": "quote"}

Media = Mapping[str, dict[str, object]]


def permalink(post_id: str) -> str:
    return f"https://x.com/i/web/status/{post_id}"


def kind_of(item: dict[str, object]) -> str:
    """`reply` si responde a otro post, `quote` si lo cita, `post` si no. Una respuesta que además cita es
    una respuesta."""
    found = {as_str(ref.get("type")) for ref in as_list(item.get("referenced_tweets"))}
    return next((kind for ref, kind in KINDS.items() if ref in found), "post")


def media_of(item: dict[str, object], media: Media) -> tuple[str, str | None]:
    """El tipo y la imagen del primer medio. Un video no tiene `url`: su imagen es la vista previa."""
    listed = as_dict(item.get("attachments")).get("media_keys")
    keys = [str(key) for key in listed] if isinstance(listed, list) else []
    if not keys:
        return "text", None
    first = media.get(keys[0], {})
    return as_str(first.get("type")) or "media", as_str(first.get("url")) or as_str(
        first.get("preview_image_url")
    )


def to_post(item: dict[str, object], asset_external_id: str, media: Media | None = None) -> Post:
    post_id = str(item["id"])
    metrics = as_dict(item.get("public_metrics"))
    reposts = as_int(metrics.get("retweet_count"))
    media_type, media_url = media_of(item, media or {})
    return Post(
        external_id=post_id,
        asset_external_id=asset_external_id,
        created_at=parse_iso(item.get("created_at")),
        text=as_str(item.get("text")),
        permalink=permalink(post_id),
        media_type=media_type,
        media_url=media_url,
        like_count=as_int(metrics.get("like_count")),
        comment_count=as_int(metrics.get("reply_count")),
        # Según la versión de la respuesta, los reposts vienen con un nombre o con el otro.
        share_count=reposts if reposts is not None else as_int(metrics.get("repost_count")),
        view_count=as_int(metrics.get("impression_count")),
        metrics={
            name: float(value) for name in EXTRA_COUNTERS if (value := as_int(metrics.get(name))) is not None
        },
        kind=kind_of(item),
        raw=item,
    )


def media_by_key(page: dict[str, object]) -> Media:
    """Los medios de una página vienen aparte, en `includes`, y cada post los nombra por su clave."""
    found = as_list(as_dict(page.get("includes")).get("media"))
    return {key: item for item in found if (key := as_str(item.get("media_key")))}


class XContentReader(ContentReader):
    def __init__(self, client: XClient) -> None:
        self._client = client

    def _query(self, window: TimeWindow) -> dict[str, str | int]:
        config = self._client.config
        query: dict[str, str | int] = {
            "max_results": config.page_size,
            "exclude": "retweets" if config.include_replies else "retweets,replies",
            config.post_fields_param: POST_FIELDS,
            "expansions": MEDIA_EXPANSION,
            "media.fields": MEDIA_FIELDS,
        }
        # X filtra por fecha: no hace falta traer de más y cortar. Cada post leído se cobra.
        if window.since is not None:
            query["start_time"] = iso(window.since)
        if window.until is not None:
            query["end_time"] = iso(window.until)
        return query

    @override
    async def list_posts(
        self, asset: Asset, token: Token, *, window: TimeWindow, limit: int | None
    ) -> Sequence[Post]:
        posts: list[Post] = []
        path = f"users/{asset.external_id}/tweets"
        async for page in self._client.pages(path, token.access_token, self._query(window)):
            media = media_by_key(page)
            for item in as_list(page.get("data")):
                if not item.get("id"):
                    continue
                posts.append(to_post(item, asset.external_id, media))
                if limit is not None and len(posts) >= limit:
                    return posts
        return posts
