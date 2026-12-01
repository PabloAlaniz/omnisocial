# Versiones de las APIs

Para quien mantiene una red: dónde está la versión de cada API, cómo se vigila y cómo se sube. La decisión
y sus porqués están en el [ADR 0017](adr/0017-version-de-api-en-un-solo-lugar.md).

## Dónde está

En una sola línea por red: `API_VERSION`, en `adapters/providers/<red>/config.py`. De ahí salen la URL base,
las URLs del OAuth y el `ApiPin` de `spec.py`, que dice además cuándo se comparó el adaptador con la
documentación de esa versión (`reviewed`), cuándo la retira la red (`sunset`) y dónde lo anuncia
(`changelog`).

```bash
uv run python scripts/versiones.py           # la tabla
uv run python scripts/versiones.py --check   # lo que conviene revisar
```

La configuración de cada red usa esa versión por defecto. Quien configura puede pedir otra
(`MetaConfig(api_version="v25.0")`), pero el catálogo de métricas y los adaptadores están probados contra la
de la librería.

Meta y WhatsApp van por la misma versión de la Graph API: una prueba compara las dos constantes, así que se
suben juntas. Instagram con login propio usa la de Meta.

## Cómo se vigila

Una tarea semanal ([`versiones.yml`](https://github.com/PabloAlaniz/omnisocial/blob/main/.github/workflows/versiones.yml))
abre un issue cuando una versión se retira en menos de 120 días o cuando pasaron seis meses desde
`reviewed`. Las pruebas de arquitectura fallan si una red no tiene `ApiPin`, si escribe la versión a mano
fuera de `config.py` o si Meta y WhatsApp quedan en versiones distintas.

Fijar la versión no detecta las bajas que una red aplica a todas las versiones a la vez (Meta lo hace con
métricas). Para eso están el changelog de la red y las [pruebas en vivo](niveles-de-soporte.md).

## Cómo se sube

1. **Leer el changelog** de la red desde la versión actual hasta la nueva. Meta recomienda saltar a la
   última y no de a una: cada salto cuesta lo mismo y la última es la que más tarda en retirarse. Su
   herramienta de migración (en el panel de la app, *Configuración → Avanzada*) lista lo que cambia para
   esa app.
2. **Cambiar `API_VERSION`** en el `config.py` de la red (en Meta, también en WhatsApp), y en el `ApiPin`
   la fecha de `reviewed` y, si la red ya la anunció, la de `sunset` de la versión nueva.
3. **Revisar lo que depende de la versión**: el catálogo de métricas (`since` y `until` de cada entrada),
   los campos que se piden (`*_FIELDS`) y la tabla de errores.
4. **Volver a grabar las respuestas** de las pruebas que cambien, sin tokens ni datos personales.
5. **Correr las [pruebas en vivo](https://github.com/PabloAlaniz/omnisocial/blob/main/.github/workflows/en-vivo.yml)**
   de la red contra cuentas reales.
6. **Actualizar la página de la red** en `docs/` si cambia algo que se ve desde afuera.

El commit es un `feat(<red>)` que dice qué versión pasa a usar la librería por defecto. Si quien la usa ve
algo distinto (una métrica que cambia de nombre, un campo que ya no viene), lleva `!` y cuenta cómo migrar.
