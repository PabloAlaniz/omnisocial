# 0018. Los avisos de Meta alcanzan para armar una bandeja

- **Estado:** Aceptada
- **Fecha:** 2026-12-15
- **Relacionadas:** [0013](0013-mensajes-sin-historial-y-bandeja.md), que definió la bandeja y qué trae un
  aviso de mensaje.

## Contexto

El [ADR 0013](0013-mensajes-sin-historial-y-bandeja.md) dice que un aviso trae lo necesario para
responder. En WhatsApp y Telegram se cumple. En Meta no: un aviso de comentario no decía en qué
publicación estaba ni a qué comentario respondía, uno de mensaje no decía de qué conversación era ni
traía sus adjuntos, y lo que la marca escribía desde la app de la red llegaba igual que lo que escribía
otra persona. Una app que guarda su bandeja a partir de los avisos tenía que volver a leer la red por cada
uno, que es justo lo que los avisos evitan.

## Decisión

**Un aviso de comentario dice dónde está.** `SocialEvent.post_external_id` lleva la publicación y
`conversation_external_id` lleva a qué responde: otro comentario o, en el primero de un hilo, la
publicación. Es la misma regla que ya seguía `Comment.object_external_id` en una lectura, así que un
comentario leído y uno avisado caen en el mismo hilo. `InboxItem` suma `post_external_id` con el mismo
sentido.

**Un aviso dice si lo escribió la marca.** `SocialEvent.from_asset` vale `True` en el eco de un mensaje
que mandó la página y en un comentario cuyo autor es el propio activo. Llega a `InboxItem.from_asset`,
que ya existía para lo leído.

**En un mensaje de Meta, la conversación es la persona.** El aviso no trae el id de la conversación de la
Graph API; trae a quién le escribió la página o quién le escribió. Ese id es el que pide `send_message`
como `Recipient`, y junto con el momento del aviso alcanza para respetar la ventana de respuesta.

**Entregado y leído son avisos sobre un mensaje, no mensajes.** Llegan como `MESSAGE` con acción
`UPDATED` y un `DeliveryStatus`. Si Meta no dice de qué mensaje habla (solo manda una marca de tiempo),
`object_external_id` queda en `None` y `occurred_at` es esa marca: vale para todo lo anterior.

**Las menciones llegan por avisos y no se leen.** Instagram no tiene forma de listar las menciones de una
cuenta: las avisa. Las de una página se podrían leer, pero una bandeja que las tiene a medias según la red
confunde más de lo que ayuda. `read_inbox` sigue trayendo comentarios, reseñas y mensajes.

**Suscribir la página a la app es de la red, no un puerto.** `meta_webhooks(config, transport)` devuelve
un `MetaWebhooks` con `subscribe` y `unsubscribe`, igual que `telegram_webhooks` registra la URL de un
bot. Cada red activa sus avisos de una forma distinta (una URL por bot, una suscripción por página, un
panel) y un puerto común no tendría nada en común.

## Lo que queda afuera

- **Leer menciones.**
- **Buscar la conversación de la Graph API a partir de la persona.** La app que quiera juntar lo avisado
  con lo leído por `list_conversations` usa `Conversation.participant_ids`.
- **Enviar adjuntos por Messenger o Instagram.** Se leen; al enviar sigue siendo solo texto.

## Consecuencias

- `SocialEvent` suma `post_external_id` y `from_asset`, e `InboxItem` suma `post_external_id`. Tienen
  valor por defecto: quien construye esos valores no tiene que cambiar nada.
- Los avisos de Meta que antes no producían nada (entregado, leído) ahora producen un evento. Una app que
  trataba todo `MESSAGE` como un mensaje nuevo tiene que mirar `action`, o usar `inbox_item_from_event`,
  que ya los descarta.
- Un eco ahora trae `from_asset=True`. Antes llegaba como un mensaje más, con la página como autora.
- `list_messages` de Meta pide además los adjuntos.

## Alternativas descartadas

- **Un campo `parent_external_id` aparte.** Habría dos formas de decir a qué responde un comentario: la
  de una lectura (`object_external_id`) y la de un aviso.
- **Descartar los ecos.** La bandeja mostraría una conversación sin lo que la marca respondió desde el
  teléfono.
- **Un puerto `WebhookSubscriber`.** Ver la última decisión.
