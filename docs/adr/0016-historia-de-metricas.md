# 0016. Historia de métricas

- **Estado:** Aceptada.
- **Fecha:** 2026-12-01
- **Relacionadas:** [0001](0001-arquitectura-en-capas.md), [0002](0002-capacidades-por-red.md), [0006](0006-cada-red-paga-lo-suyo.md)

## Contexto

Las redes casi no guardan historia. Meta devuelve los seguidores de los últimos 30 días; las métricas se
dan de baja y lo viejo se pierde con ellas (las impresiones de una página de Facebook, en 2025 y 2026);
varias redes solo dan el valor de hoy (seguidores, contadores de una publicación). Quien quiere ver cómo
cambió una cuenta en un año tiene que ir guardando una foto por día, y cada app lo resolvía a su manera:
con qué clave, en qué zona horaria cae cada punto, qué pasa cuando la conexión se borra y se vuelve a
crear.

## Decisión

**La librería guarda la historia, pero no decide cuándo.** Un puerto nuevo, `MetricHistory`, guarda un
valor por activo, objeto, métrica y día, y lo lee. Los casos de uso `record_insights`, `record_values` y
`record_posts` guardan; `read_history` lee. Quién llama y cada cuánto (un cron diario, en general) es de
la app: el núcleo no programa nada.

**La historia es de la identidad del activo en la red, no del id que le dio la librería.** La clave
(`HistoryKey`) es red, tipo de activo e id en la red. Si la conexión se borra y se vuelve a crear, el
activo nuevo encuentra su historia. Por lo mismo, dos conexiones que administran el mismo activo la
comparten: los números son del activo, no de quién lo conectó.

**Un valor por día, en la zona donde la red cierra los días.** Cada red declara en qué zona cierra los
días (`InsightsReader.day_zone`, UTC por defecto; Meta, la hora del Pacífico) y la lectura de métricas lo
devuelve (`InsightsRead.day_zone`). Un punto que termina a las 00:00 del día X+1 es del día X
(`day_of`). Guardar el mismo día otra vez pisa el valor: se puede repetir una corrida sin duplicar.

**Las métricas se guardan con el nombre propio de la red.** Una métrica común (`CanonicalMetric`) se
guarda con el nombre al que la tradujo el catálogo. Si Meta da de baja una métrica y el catálogo pasa a
otra, la historia vieja no se mezcla con la nueva: son series distintas, como lo son los números.

**Un objeto del activo es un `subject`.** Vacío es el activo; si no, el id en la red de algo del activo,
como una publicación. Así los contadores de cada publicación entran en la misma tabla.

**Leer la historia no pide un token.** Se busca el activo y se lee lo guardado, aunque la conexión haya
vencido: la historia sirve justamente cuando la red ya no responde.

**Son números: no se cifra nada.** La tabla `omnisocial_metric_history` no guarda tokens ni contenido. La
crea `create_schema`, como las demás.

## Lo que queda afuera

- **Programar las corridas.** Es de la app, igual que programar publicaciones.
- **Rellenar huecos o interpolar.** Si un día no se guardó, no hay valor ese día.
- **Traducir nombres comunes al leer.** `read_history` lee por el nombre con que se guardó.
- **Borrar la historia al desconectar.** `forget` existe, pero lo llama la app: desconectar no es dejar de
  querer los números.

## Consecuencias

- `Omnisocial.build` acepta `history`. Si falta, queda en memoria y se pierde al reiniciar, como
  `publications`.
- `InsightsReader` suma la propiedad `day_zone`, con valor por defecto en el puerto: las redes que
  heredan del puerto no cambian; la que cierra los días en otra zona la redefine.
- Meta pide los totales diarios de Instagram de a un día por llamada: guardar treinta días cuesta treinta
  llamadas. Conviene pedir solo lo que falta (`read_history.last_day`).
- Quien guardó con `CanonicalMetric.VIEWS` de una página antes del cambio de catálogo y después, tiene dos
  series: `page_views_total` y `page_media_view`.

## Alternativas descartadas

- **Guardar por id del activo.** Más simple, pero la historia se pierde al reconectar, que es justo cuando
  más se la necesita.
- **Guardar por nombre común.** Mezcla métricas distintas bajo el mismo nombre cuando la red cambia la
  definición.
- **Que la librería programe las fotos.** Necesita un proceso que corra siempre, y eso es de la app.
