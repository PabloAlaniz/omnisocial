# 0015. Números y detalle de una publicación

- **Estado:** Aceptada
- **Fecha:** 2026-11-30
- **Relacionadas:** [0002](0002-capacidades-por-red.md), [0007](0007-descripcion-y-contrato-de-una-red.md)

**En resumen.** Una publicación puede traer más contadores que los cuatro comunes, con el nombre de la
red, y una red puede ofrecer el detalle de una publicación: sus números abiertos por una dimensión.

## Contexto

`Post` tenía cuatro contadores: likes, comentarios, compartidos y vistas. Alcanzan para una red social,
pero no para un envío de email, que se mide en enviados, aperturas, clics, rebotes y bajas. Tampoco
para lo que las redes sociales dan por publicación y hoy no se lee: alcance, guardados, tiempo de
reproducción.

Además, varias redes abren los números de una publicación por una dimensión: los clics de un email por
link, sus aperturas por país, las vistas de un video por fuente de tráfico. Eso no entra en las métricas
de un activo (`InsightsReader`), que son series en el tiempo de la cuenta entera.

## Decisión

**Los contadores propios van en `Post.metrics`, con el nombre de la red.** Es un mapa de nombre a
número. Los cuatro contadores comunes siguen siendo campos: son lo que se puede comparar entre redes.
Lo que la red no informó no figura: nunca un cero inventado.

**El detalle de una publicación es una capacidad aparte, `post_insights`.** El puerto
`PostInsightsReader.read_post` devuelve un `PostInsights`: la publicación con sus números al día y sus
desgloses (`Breakdown`), cada uno con filas de una etiqueta y números. El caso de uso es
`read_post_insights`. Una publicación que no existe o es de otro activo vuelve como `NOT_FOUND`.

**Los nombres de los desgloses y de sus números son los de la red.** No hay catálogo común todavía: con
una sola red que los ofrece, no se sabe qué tienen en común.

**No se convierte nada.** Una tasa sale en la escala en que la manda la red; la página de la red dice
cuál es.

## Lo que queda afuera

- Los datos por persona (quién abrió, quién hizo clic): son datos de terceros y no son un total.
- Un catálogo de nombres comunes para los contadores de una publicación, como el de las métricas de un
  activo. Se suma cuando haya dos redes para comparar.
- Series en el tiempo de una publicación más allá de lo que la red entregue como desglose.

## Consecuencias

- `Capability.POST_INSIGHTS`, `Provider.post_insights` y una columna nueva en la matriz.
- `Post.metrics` es un campo nuevo con valor por defecto: nada de lo que ya construye un `Post` cambia.
- El contrato común prueba la capacidad nueva como las demás: cómo traduce cada clase de error.
- Una red sin permisos (un token que da acceso a toda la cuenta) lo declara en su arnés
  (`has_scopes`), y el OAuth estándar no manda `scope` si no hay nada que pedir.

## Alternativas descartadas

- **Sumar campos a `Post` por cada número.** Cada red nueva agregaría los suyos y la mayoría quedaría
  vacía en las demás.
- **Leer los números de `Post.raw`.** Es la respuesta cruda de la red: no tiene forma estable y puede
  traer datos que no hay que exponer.
- **Un método más en `ContentReader`.** Obligaría a todas las redes que leen publicaciones a
  implementarlo, aunque no tengan detalle.
