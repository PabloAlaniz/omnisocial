# Mailchimp

Las audiencias de una cuenta de Mailchimp, con sus envíos de email y los números de cada uno.

## Qué cubre

| Capacidad       | Qué hace                                                                          |
|-----------------|-----------------------------------------------------------------------------------|
| `login`         | Autorizar y canjear el código. El token no vence: no hay nada que renovar.        |
| `assets`        | Cada audiencia de la cuenta es un activo (`mailchimp_audience`).                  |
| `content`       | Los envíos de una audiencia, cada uno con sus números en `Post.metrics`.          |
| `post_insights` | El detalle de un envío: clics por link, dominios, lugares y las primeras 24 horas. |
| `insights`      | Suscriptores de la audiencia y su actividad día por día.                          |

**No es una red social**, pero se maneja igual: una cuenta que se conecta, activos que se eligen, cosas que
se publican y números que se leen. Un envío es una publicación: el asunto es el texto, las aperturas
únicas son las vistas y los reenvíos, los compartidos.

**Sin datos por destinatario.** Quién abrió o hizo clic en un envío está en la API, pero son direcciones
de email de terceros: el adaptador solo lee totales.

**Sin publicar.** Crear y mandar campañas queda afuera.

## Crear la app

1. En Mailchimp, *Account & billing → Extras → Registered apps → Register an app*.
2. La URL de retorno: `https://api.ejemplo.com/oauth/mailchimp/callback`.
3. Copiar el **client ID** y el **client secret**.

La app sirve para cualquier cuenta de Mailchimp, no solo para la que la registró, y no pasa por una
revisión.

Documentación oficial: [Access data on behalf of other users with OAuth 2](https://mailchimp.com/developer/marketing/guides/access-user-data-oauth-2/)
y la [especificación de la Marketing API](https://github.com/mailchimp/mailchimp-client-lib-codegen/blob/main/spec/marketing.json)
(verificado 2026-11).

## Armado

```python
import os

from omnisocial.httpx import HttpxTransport, RetryingTransport
from omnisocial.mailchimp import MailchimpConfig, mailchimp_provider

mailchimp = mailchimp_provider(
    MailchimpConfig(
        client_id=os.environ["MAILCHIMP_CLIENT_ID"],
        client_secret=os.environ["MAILCHIMP_CLIENT_SECRET"],
    ),
    RetryingTransport(HttpxTransport()),
)
```

Sin `client_id` ni `client_secret` no hay diálogo de OAuth, y la cuenta se conecta con una clave de API.

## Conectar

Con el diálogo de OAuth, como cualquier red. O con una **clave de API** que la persona genera en
*Account & billing → Extras → API keys*, sin app:

```python
from omnisocial import Token, TokenKind

connected = await social.register_system_connection.execute(
    "mailchimp", owner="cliente-1", token=Token(TokenKind.SYSTEM, "0123456789abcdef-us21")
)
```

La clave se comprueba antes de guardarse: tiene que servir y ver al menos una audiencia. Las dos formas
andan a la vez; conectar la misma cuenta de nuevo actualiza la conexión que ya estaba.

## Permisos

Mailchimp no reparte el acceso en permisos: un token o una clave dan acceso a toda la cuenta, con el rol
del usuario que los generó. `LOGIN_SCOPES` y `CONNECT_SCOPES` están vacíos.

## Tokens

El token de OAuth **no vence** y no tiene token de renovación. Deja de servir cuando la persona le quita
el acceso a la app (*Account & billing → Extras → API keys → Authorized applications*). No hay un
endpoint para revocarlo: `disconnect` borra la conexión acá y el permiso queda en Mailchimp hasta que la
persona lo quite.

Cada cuenta vive en un **centro de datos** (`us21`), que va en el nombre del servidor de la API. Una
clave lo trae como sufijo (`…-us21`); un token de OAuth no, así que después del canje se le pregunta a
`/oauth2/metadata` y queda anotado en `Token.server`.

## Envíos y su detalle

```python
from omnisocial import Done, TimeWindow

posts = await social.list_posts.execute(audience_id, window=TimeWindow(since, until))
if isinstance(posts, Done):
    for post in posts.value:
        post.text, post.created_at, post.metrics["emails_sent"], post.metrics["open_rate"]

detail = await social.read_post_insights.execute(audience_id, post_id=post.external_id)
if isinstance(detail, Done):
    links = detail.value.breakdown("links")
```

Lo que trae `Post.metrics`, con el nombre de Mailchimp:

| Nombre | Qué es |
|--------|--------|
| `emails_sent`, `unsubscribed`, `abuse_reports` | Enviados, bajas y quejas de spam. |
| `hard_bounces`, `soft_bounces`, `syntax_errors` | Rebotes. |
| `opens_total`, `unique_opens`, `open_rate` | Aperturas. La tasa es una fracción de 0 a 1. |
| `clicks_total`, `unique_clicks`, `unique_subscriber_clicks`, `click_rate` | Clics. La tasa, de 0 a 1. |
| `forwards_count`, `forwards_opens` | Reenvíos. |
| `total_orders`, `total_spent`, `total_revenue` | Ventas, si la cuenta tiene una tienda conectada. |
| `list_open_rate`, `list_click_rate`, `list_sub_rate`, `list_unsub_rate` | El promedio de la audiencia, **de 0 a 100**. |
| `industry_open_rate`, `industry_click_rate`, `industry_bounce_rate`, `industry_unsub_rate`, `industry_abuse_rate` | El promedio del rubro de la cuenta. |

`Post.media_type` es el tipo de envío (`regular`, `plaintext`, `absplit`, `rss`, `variate`, `automation`).

Los desgloses del detalle (`PostInsights.breakdowns`):

| Nombre | Una fila por | Números |
|--------|--------------|---------|
| `links` | Link del email, del más clickeado al menos (hasta 100) | `total_clicks`, `unique_clicks`, `click_percentage`, `unique_click_percentage` |
| `domains` | Dominio de email (los cinco principales) | `emails_sent`, `delivered`, `bounces`, `opens`, `clicks`, `unsubs` y sus `_pct` |
| `locations` | País y región (`AR-B`, hasta 100) | `opens` |
| `timeseries` | Hora, las primeras 24 después del envío | `emails_sent`, `unique_opens`, `recipients_clicks` |

El detalle trae además el link a la versión web del email en `Post.permalink`.

## Métricas de la audiencia

| Nombre | Período | Qué es |
|--------|---------|--------|
| `member_count` (`FOLLOWERS`) | `LIFETIME` | Suscriptores al momento de leer. No hay serie histórica del total. |
| `subs`, `unsubs`, `other_adds`, `other_removes` | `DAY` | Altas y bajas del día. |
| `emails_sent`, `unique_opens`, `recipient_clicks`, `hard_bounce`, `soft_bounce` | `DAY` | Actividad del día. |

La actividad diaria llega hasta 180 días atrás y no cuenta lo que mandan las automatizaciones.

## Límites

| Qué | Límite |
|-----|--------|
| Pedidos simultáneos | 10 por usuario de Mailchimp (no por clave). Pasarse responde 429. |
| Tiempo de un pedido | 120 segundos. |
| Tamaño de página | Hasta 1000; se piden de a 200 (`MailchimpConfig.page_size`). |

## Errores

Mailchimp responde con un `problem+json`; lo que declara `ERRORS` en `spec.py` se decide por su `title`:

| Código | Resultado |
|--------|-----------|
| `API Key Invalid`, o cualquier 401 | La conexión queda inválida |
| `Wrong Datacenter` | La conexión queda inválida |
| `Forbidden` | `MISSING_PERMISSION`: el rol del usuario no deja ver eso |
| `Too Many Requests` | `RATE_LIMITED` |

## Lo que conviene saber

- `/reports` trae los envíos de **toda la cuenta** y no deja filtrar por audiencia ni ordenar: se piden
  los de la ventana y se filtran acá. Leer sin ventana recorre toda la historia de la cuenta.
- El detalle de un envío son cinco pedidos, cuatro de ellos a la vez: entra en el límite de 10.
- Un email de una automatización tiene reporte pero no es una campaña: su detalle sale sin link.
- Las tasas no están todas en la misma escala (ver la tabla de envíos). Salen como las manda Mailchimp.
- El centro de datos va en el nombre del servidor, así que solo se acepta con su forma (`us21`): una clave
  mal pegada se rechaza sin llamar a nadie.

!!! warning "A confirmar con la API real"
    - Los títulos exactos de los errores 403 y 429 (`Forbidden`, `Wrong Datacenter`, `Too Many Requests`)
      salen del glosario de errores, no de respuestas reales.
    - Si `/reports` incluye los emails de automatizaciones, y con qué `type`.
    - Que `/oauth2/metadata` solo acepte el esquema `OAuth` en la cabecera.
    - Que `expires_in` venga en 0 en la respuesta del canje.

Qué tan probada está esta red lo dice la columna "Soporte" de la [matriz de redes](index.md); qué
quiere decir cada nivel, [niveles de soporte](niveles-de-soporte.md).
