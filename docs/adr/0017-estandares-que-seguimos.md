# 0017. Estándares que seguimos

- **Estado:** Aceptada.
- **Fecha:** 2026-12-01
- **Relacionadas:** [0001](0001-arquitectura-en-capas.md), [0011](0011-redes-federadas-y-credenciales.md), [0012](0012-consultas-auxiliares-y-ritmo.md)

## Contexto

La librería habla HTTP y OAuth 2.0 con muchas redes. Cada una se aparta del estándar a su manera, pero lo
que comparten (el canje del código, la revocación, cuándo volver a probar) lo resuelve el núcleo una sola
vez: `StandardOAuth`, `HttpResponse` y los transportes que envuelven a todos. Hasta ahora los RFC se
citaban sueltos en algún docstring, y no había un lugar que dijera cuáles se siguen, en qué parte y qué
queda afuera a propósito. Al compararlos con el código aparecieron tres huecos:

- `Retry-After` se leía solo como segundos. Con una fecha, el reintento no esperaba lo que la red pedía.
- Al desconectar se revocaba el token de acceso y el de renovación podía quedar vivo.
- En una red federada, el código del callback se canjeaba sin comprobar qué servidor lo había dado.

## Decisión

**Cuando una red sigue un estándar, el núcleo lo sigue entero; cuando se aparta, la red lo declara.** Lo
estándar vive en `adapters/http/`. Lo que una red hace distinto se declara en su `OAuthSpec` o se resuelve
en su adaptador, con un comentario que diga en qué se aparta.

**Estos son los RFC que seguimos, y dónde:**

| RFC | Qué | Dónde |
|---|---|---|
| [6749](https://www.rfc-editor.org/rfc/rfc6749) | OAuth 2.0 con código de autorización; `invalid_grant` es una credencial muerta | `adapters/http/oauth2.py` |
| [6750](https://www.rfc-editor.org/rfc/rfc6750) | El token de acceso en `Authorization: Bearer` | `adapters/http/headers.py` |
| [7636](https://www.rfc-editor.org/rfc/rfc7636) | PKCE, solo con `S256`; el test usa el vector del apéndice B | `domain/authorization.py` |
| [7009](https://www.rfc-editor.org/rfc/rfc7009) | Revocar el token de renovación si lo hay, con `token_type_hint` | `StandardOAuth.revoke` |
| [9110](https://www.rfc-editor.org/rfc/rfc9110) §10.2.3 | `Retry-After` como segundos o como fecha HTTP, contada desde `Date` | `HttpResponse.retry_after` |
| [9207](https://www.rfc-editor.org/rfc/rfc9207) | `iss` en el callback: en una red federada, la respuesta tiene que venir del servidor elegido | `AuthorizationRequest.accepts_issuer` |
| [9700](https://www.rfc-editor.org/rfc/rfc9700) | Buenas prácticas de seguridad de OAuth 2.0: la lista contra la que se revisa lo anterior | Abajo |

**Del RFC 9700 cumplimos:** PKCE con `S256` en toda red que lo acepta; `state` aleatorio, de un solo uso
y con vencimiento (diez minutos por defecto); `redirect_uri` fija por red y comparada por la red; el
token de renovación que rota se guarda con compare-and-swap, así dos procesos no renuevan con el mismo; la
defensa contra el ataque de mezcla donde puede ocurrir (RFC 9207); y ningún token en los mensajes de error.

**Del RFC 9700 no cumplimos, porque la red no deja:** Meta y Threads piden el token en la URL
(`access_token=`), no en una cabecera. Se compensa sin repetir nunca el cuerpo de una respuesta de esas
redes en un error (`HttpResponse.status_summary`). Las redes que no aceptan PKCE (TikTok en web) quedan
protegidas solo por el `state` y por el secreto de la app.

**`iss` se compara solo en las redes federadas.** El ataque de mezcla necesita que uno de los servidores
de autorización sea del atacante. En una red fija (Google, X, Reddit) eso no pasa; en Mastodon o Pixelfed
cualquiera levanta un servidor. Una respuesta sin `iss` pasa, porque no todos los servidores lo mandan.

**Revocar es un solo pedido.** Se manda el token de renovación, y no los dos: Google responde con un error
al revocar un token que ya no vale, y eso haría fallar la desconexión. Una red que solo acepta el de
acceso lo declara con `OAuthSpec.revoke_refresh=False` (TikTok).

**Una fecha de `Retry-After` se cuenta desde la cabecera `Date` de la misma respuesta.** Es el reloj de la
red: así no importa si el nuestro anda corrido. Si la red no manda `Date`, se usa la hora del `Clock` de
quien llama; sin ninguna de las dos, no se sabe cuánto esperar.

**Un RFC nuevo se suma a esta tabla** en el mismo pull request que el cambio, y el docstring de lo que lo
implementa lo cita con su número.

## Lo que queda afuera

- **`OAuthSpec.issuer` para las redes fijas.** Sin un servidor ajeno con quien mezclar, comparar `iss` no
  protege nada.
- **Exigir `iss`.** El RFC 9207 lo pide cuando el servidor anuncia que lo manda, y eso se sabe por sus
  metadatos (RFC 8414), que hoy no se leen.
- **Metadatos del servidor de autorización ([RFC 8414](https://www.rfc-editor.org/rfc/rfc8414)).** Las
  redes fijas tienen URLs conocidas; en Mastodon serviría para leer el `issuer` exacto y si manda `iss`.
  Queda para cuando haga falta.
- **Paginar con la cabecera `Link` ([RFC 8288](https://www.rfc-editor.org/rfc/rfc8288)).** Mastodon la
  manda, pero recorrer con `max_id` funciona igual y `follow()` ya corta los recorridos que no terminan.
- **Las cabeceras `RateLimit` de la IETF.** Siguen siendo un borrador, no un RFC. Las cabeceras propias de
  cada red (`x-ratelimit-reset`, etcétera) se leen donde la red las manda.
- **Problem Details ([RFC 9457](https://www.rfc-editor.org/rfc/rfc9457)).** Es para servidores. Ninguna de
  las redes lo usa en sus errores, y la librería no expone una API HTTP propia más allá del callback.

## Consecuencias

- `HttpResponse.retry_after` acepta `now` por nombre. Los clientes que tienen reloj (Mastodon, X, Bluesky)
  se lo pasan; los demás funcionan igual con la `Date` de la respuesta.
- `OAuthSpec` suma `revoke_refresh`, activado por defecto. Una red nueva con OAuth estándar revoca el
  token de renovación sin hacer nada.
- `complete_authorization.execute` suma `iss`, y `Refusal` suma `ISSUER_MISMATCH`. Quien arma el callback
  a mano tiene que pasarle el `iss` del pedido; las rutas de Starlette ya lo hacen.
- Lo que no se pudo probar contra las APIs reales queda para las [pruebas en vivo](../pruebas-en-vivo.md):
  que Google y TikTok acepten `token_type_hint`, y que Mastodon mande `iss`.

## Alternativas descartadas

- **Revocar los dos tokens.** Cubre una red que no corta los de acceso al revocar el de renovación, pero
  Google falla al revocar el segundo, que ya no vale.
- **Comparar `iss` también en las redes fijas.** Más código y más datos por red, sin un ataque que frenar.
- **Leer `Retry-After` desde nuestro reloj siempre.** Pide pasar un `Clock` a todos los clientes y a los
  transportes, y una diferencia de reloj con la red cambia la espera.
