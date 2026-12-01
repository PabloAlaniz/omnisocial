# 0017. La versión de cada API, en un solo lugar

- **Estado:** Aceptada.
- **Fecha:** 2026-12-01
- **Relacionadas:** [0007](0007-descripcion-y-contrato-de-una-red.md), [0014](0014-operar-en-produccion.md)

## Contexto

Cada red declaraba la versión de su API en su descripción (`ApiPin`), y una tarea semanal avisaba cuando
una se acercaba a su retiro o hacía seis meses que nadie la miraba. Pero:

- Meta, Instagram y LinkedIn no tenían `ApiPin`: la versión era obligatoria y la elegía quien configuraba.
  La tarea semanal no las miraba, y la librería no decía contra qué versión estaba probada. En el pull
  request de la historia de métricas apareció que Meta estaba atrasada sin que nada avisara.
- La versión estaba escrita varias veces dentro de una misma red: en la URL base, en las URLs del OAuth de
  `spec.py`, en el `ApiPin` y, en Threads, en el lector de métricas. Subirla era buscar y reemplazar, y una
  copia olvidada seguía llamando a la versión vieja.
- Meta y WhatsApp hablan con la misma Graph API, pero nada comprobaba que fueran por la misma versión.

Las bibliotecas que hablan con APIs versionadas (los SDK de Stripe o de Meta, por ejemplo) fijan la versión
en el código, en un solo lugar, y cada versión de la biblioteca trae por defecto la versión de la API con
la que se probó. Quien quiere otra la pide a propósito.

## Decisión

**La versión se escribe una vez por red: `API_VERSION`, en su `config.py`.** De ahí salen la URL base, las
URLs del OAuth y el `ApiPin` de `spec.py`. Subirla es cambiar esa línea y la fecha de revisión.

**Toda red tiene `ApiPin`, y la configuración usa esa versión por defecto.** Quien configura puede pedir
otra (`MetaConfig(api_version="v25.0")`), sabiendo que el catálogo y los adaptadores están probados contra
la de la librería. Las redes que no numeran versiones (Reddit, Bluesky) lo dicen en `API_VERSION`, para que
la tarea semanal igual pida revisarlas cada seis meses.

**Las pruebas de arquitectura lo hacen cumplir** (`tests/architecture/test_versiones_de_api.py`):

- cada red declara `API_VERSION` y su `ApiPin` la lee, sin escribir la versión a mano;
- ninguna URL con versión (`https://…/v3`) aparece fuera de un `config.py`;
- Meta y WhatsApp van por la misma versión de la Graph API. La prueba compara las dos constantes: las redes
  siguen sin importarse entre sí.

**Cambiar la versión por defecto es un cambio de la librería.** Va en su propio commit, con lo que cambia
para quien la usa. Si cambia lo que devuelve (métricas que se renombran, campos que desaparecen), lleva `!`.

## Lo que queda afuera

- **Los caminos de cada endpoint** (`{page_id}/feed`, `api/v1/statuses`) siguen en el módulo que los usa.
  Juntarlos en un archivo no ayuda a subir de versión: lo que cambia entre versiones son campos y
  métricas, y eso ya vive en constantes por módulo y en el catálogo de métricas.
- **Las bajas que no dependen de la versión.** Meta dio de baja `page_impressions` en todas las versiones a
  la vez: fijar la versión no lo detecta. Eso lo cubren el changelog de cada red y las pruebas en vivo.

## Consecuencias

- `MetaConfig`, `InstagramConfig` y `LinkedInConfig` ya no exigen `api_version`. Pasarla sigue andando.
- `ApiPin` es parte de `omnisocial.network`, para las redes que viven en un paquete aparte.
- Una red nueva sale de `scripts/nueva_red.py` con `API_VERSION` y su `ApiPin`.
- Cómo se sube una versión está en [Versiones de las APIs](../versiones-de-api.md).

## Alternativas descartadas

- **Un archivo central con la versión de todas las redes.** Rompe la regla de que ninguna red edita un
  archivo central ([ADR 0007](0007-descripcion-y-contrato-de-una-red.md)) y junta cosas que cambian a ritmos
  distintos.
- **Dejar la versión obligatoria en Meta y LinkedIn.** Cada aplicación elegía una versión distinta de la que
  probó la librería, y nadie avisaba cuando quedaba vieja.
- **Un módulo compartido para la Graph API entre Meta y WhatsApp.** Haría que una red dependa de otra; una
  prueba que compara las dos constantes alcanza.
