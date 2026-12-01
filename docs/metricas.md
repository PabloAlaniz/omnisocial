# Métricas

Cada red llama a sus métricas de otra forma, y los nombres cambian entre versiones de la API. La librería
ofrece unas pocas **métricas comunes** (`CanonicalMetric`) que se traducen al nombre de cada red, y deja
pedir cualquier otra por su nombre nativo.

Los ejemplos suponen un `social` armado como en [Instalar y armar](instalar-y-armar.md) y un `asset_id`
sacado de [`list_assets`](conectar.md#usar-los-activos).

```python
from datetime import datetime, timedelta, timezone

from omnisocial import CanonicalMetric, InsightsRead, Period, Refused, TimeWindow

until = datetime.now(timezone.utc)
result = await social.read_insights.execute(
    asset_id,
    metrics=[CanonicalMetric.FOLLOWERS, CanonicalMetric.REACH, "page_video_views"],
    period=Period.DAY,
    window=TimeWindow(until - timedelta(days=30), until),
)
match result:
    case InsightsRead(series=series, unresolved=unresolved):
        for s in series:
            s.name, s.canonical, [(p.end_time, p.value) for p in s.points]
        # `unresolved`: métricas comunes sin traducción para ese activo y esa versión de la API
    case Refused(reason=reason):
        ...  # conexión vencida, permiso faltante, red sin métricas…
```

| Métrica común | Qué mide |
|---|---|
| `FOLLOWERS` | Seguidores |
| `REACH` | Cuentas distintas que vieron algo |
| `IMPRESSIONS` | Veces que se mostró algo |
| `VIEWS` | Reproducciones o vistas |
| `ENGAGEMENTS` | Interacciones (likes, comentarios, compartidos…) |

`Period` es `DAY`, `WEEK`, `DAYS_28` o `LIFETIME`, según lo que ofrezca la red.

Una métrica común que la red no tiene para ese activo no es un error: vuelve en `unresolved` y las demás
llegan igual. Qué traduce cada red, y desde qué versión de la API, está en su página (por ejemplo, el
[catálogo de Meta](meta.md)).

## Los números de una publicación

Además de los cuatro contadores comunes (`like_count`, `comment_count`, `share_count`, `view_count`), una
publicación trae en `Post.metrics` los demás números que la red informa, con el nombre de la red. Si la
red ofrece el detalle (`post_insights`), `read_post_insights` devuelve la publicación con sus números al
día y sus desgloses:

```python
from omnisocial import Done

detail = await social.read_post_insights.execute(asset_id, post_id="c0000000a2")
if isinstance(detail, Done):
    detail.value.post.metrics
    for breakdown in detail.value.breakdowns:
        breakdown.name, [(row.label, row.values) for row in breakdown.rows]
```

Qué números y qué desgloses trae cada red está en su página (por ejemplo, [Mailchimp](mailchimp.md)).

## Cuánto tiempo por llamada

Cada red limita cuánto tiempo devuelve por llamada. En Meta, una ventana más larga se parte sola
(`MetaConfig.insights_max_span`); en las demás, ver la página de la red.

## Guardar la historia

Las redes guardan poco hacia atrás: Meta devuelve los seguidores de los últimos 30 días, y una métrica
que se da de baja se lleva su historia. La librería guarda **una foto por día** de las métricas de un
activo y la deja leer después, aunque la red ya no la tenga o la conexión haya vencido.

**El reloj lo pone quien llama.** La librería no programa nada: lo habitual es un cron diario que guarda
lo que falta desde el último día guardado.

```python
from datetime import date, timedelta

from omnisocial import CanonicalMetric, DailyValue, Done, RecordedInsights, Refused, TimeWindow

ayer = date.today() - timedelta(days=1)  # en la app; el núcleo no mira el reloj
ultimo = await social.read_history.last_day(asset_id)
desde = ultimo.value + timedelta(days=1) if isinstance(ultimo, Done) and ultimo.value else ayer

result = await social.record_insights.execute(
    asset_id,
    metrics=[CanonicalMetric.REACH, "page_follows"],
    since=desde,
    until=ayer,
)
match result:
    case Done(RecordedInsights(values=values, days=days, unresolved=unresolved, empty=empty)):
        ...  # `empty`: métricas pedidas que no trajeron puntos en esos días
    case Refused(reason=reason):
        ...

# Lo que la app consiguió por otro lado, como los contadores de un perfil.
await social.record_values.execute(asset_id, [DailyValue(ayer, "followers_count", 1520)])

# Los contadores de cada publicación (likes, comments, shares, views), como valores de ese día.
await social.record_posts.execute(asset_id, day=ayer, window=TimeWindow(), limit=50)

series = await social.read_history.execute(
    asset_id, metrics=["page_follows"], since=ayer - timedelta(days=365), until=ayer
)
```

- **Un valor por métrica y por día.** Guardar el mismo día otra vez pisa el valor: repetir una corrida no
  duplica nada.
- **Los días son los de la red.** Cada red cierra los días en su zona horaria (Meta, en la del Pacífico;
  la mayoría, en UTC) y `record_insights` pide los días enteros en esa zona. Un punto que termina a las
  00:00 del día siguiente es de ese día (`day_of`).
- **Se guarda con el nombre propio de la red.** `CanonicalMetric.REACH` de una página de Meta se guarda
  como `page_total_media_view_unique`, y se lee con ese nombre. Si el catálogo cambia, la serie nueva es
  otra.
- **Los objetos del activo van aparte.** `subject` vacío es el activo; las publicaciones se guardan con
  su id en la red. `read_history.execute(..., subject=None)` trae todo.
- **La historia es de la identidad del activo en la red**, no del id del activo: si la conexión se borra
  y se vuelve a crear, sigue ahí; y si dos conexiones administran el mismo activo, la comparten.
- **Dónde se guarda.** Por defecto, en memoria (se pierde al reiniciar). Para guardarla de verdad, se pasa
  `history=PostgresMetricHistory(pool)` a `Omnisocial.build`; la tabla la crea `create_schema`. Para
  borrar la historia de un activo, `forget` del almacén.

Por qué se decidió así: [ADR 0016](adr/0016-historia-de-metricas.md).
