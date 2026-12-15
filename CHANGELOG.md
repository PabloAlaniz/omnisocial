# Changelog

## [0.7.0](https://github.com/PabloAlaniz/omnisocial/compare/v0.6.0...v0.7.0) (2026-12-15)


### Features

* **meta:** los avisos traen el hilo, los adjuntos, los ecos y el estado de entrega ([#39](https://github.com/PabloAlaniz/omnisocial/issues/39)) ([3a07040](https://github.com/PabloAlaniz/omnisocial/commit/3a07040c0ed1d5cf62b4f882842886a3a376c745))

## [0.6.0](https://github.com/PabloAlaniz/omnisocial/compare/v0.5.0...v0.6.0) (2026-12-07)


### Features

* seguir los RFC 9110, 7009 y 9207 en reintentos, revocación y callback ([#30](https://github.com/PabloAlaniz/omnisocial/issues/30)) ([7ab1fa1](https://github.com/PabloAlaniz/omnisocial/commit/7ab1fa19beaeb7006286bd97483c24db139cdf87))
* **x:** respuestas, citas, guardados, clase de post e imagen ([#32](https://github.com/PabloAlaniz/omnisocial/issues/32)) ([9c434bd](https://github.com/PabloAlaniz/omnisocial/commit/9c434bd6d875f28b6910401efb6acdedb88c0799))

## [0.5.0](https://github.com/PabloAlaniz/omnisocial/compare/v0.4.0...v0.5.0) (2026-12-01)


### ⚠ BREAKING CHANGES

* el catálogo de páginas de Meta traduce REACH a page_total_media_view_unique e IMPRESSIONS y VIEWS a page_media_view; las visitas a la página se piden por nombre (page_views_total).

### Features

* historia de métricas (foto diaria) y Meta con métricas vigentes ([#27](https://github.com/PabloAlaniz/omnisocial/issues/27)) ([9fde65b](https://github.com/PabloAlaniz/omnisocial/commit/9fde65b099877c8f90683bd3138e44247508ca05))

## [0.4.0](https://github.com/PabloAlaniz/omnisocial/compare/v0.3.2...v0.4.0) (2026-11-30)


### Features

* las redes comparten cómo leen respuestas y arman sus errores ([#20](https://github.com/PabloAlaniz/omnisocial/issues/20)) ([45b297f](https://github.com/PabloAlaniz/omnisocial/commit/45b297f1dba9525dc306bedd0a99e5a6435701af))
* **mailchimp:** red nueva, números propios y detalle de una publicación ([#25](https://github.com/PabloAlaniz/omnisocial/issues/25)) ([b6892a7](https://github.com/PabloAlaniz/omnisocial/commit/b6892a7723d756867773a1176defa42bcdf1f562))


### Bug Fixes

* el límite de uso se lee igual en todas las redes; últimas copias de [#20](https://github.com/PabloAlaniz/omnisocial/issues/20) ([#22](https://github.com/PabloAlaniz/omnisocial/issues/22)) ([0cecede](https://github.com/PabloAlaniz/omnisocial/commit/0cecede4d38f85b206018399773eda83af7c4863))
* los secretos no aparecen en errores ni en un repr; números siempre finitos ([#23](https://github.com/PabloAlaniz/omnisocial/issues/23)) ([5949ba4](https://github.com/PabloAlaniz/omnisocial/commit/5949ba493fbd6b73409cc01fa4d72cf7a2f73e56))
* una API que repite el cursor ya no deja el recorrido pidiendo para siempre ([#24](https://github.com/PabloAlaniz/omnisocial/issues/24)) ([8e680ee](https://github.com/PabloAlaniz/omnisocial/commit/8e680eea2e767c9c34d66b03615206e260dcaaa2))

## [0.3.2](https://github.com/PabloAlaniz/omnisocial/compare/v0.3.1...v0.3.2) (2026-11-29)


### Bug Fixes

* datos mal formados de afuera ya no terminan en excepción; CodeQL y fuzzing en CI ([#17](https://github.com/PabloAlaniz/omnisocial/issues/17)) ([2a36f93](https://github.com/PabloAlaniz/omnisocial/commit/2a36f93d365b7d62c819648dfd6e667c22ac485d))
* una fecha imposible en Reddit, LinkedIn o Bluesky ya no termina en excepción ([#18](https://github.com/PabloAlaniz/omnisocial/issues/18)) ([46c90f8](https://github.com/PabloAlaniz/omnisocial/commit/46c90f861bbcb4c73df307ea734cba57ee5ed9cc))


### Documentation

* estructura común de las páginas de red y ADR con índice y plantilla ([#15](https://github.com/PabloAlaniz/omnisocial/issues/15)) ([4bbbccd](https://github.com/PabloAlaniz/omnisocial/commit/4bbbccd062d1a7bcbc8a158f99784c6e5fe64ae9))

## [0.3.1](https://github.com/PabloAlaniz/omnisocial/compare/v0.3.0...v0.3.1) (2026-11-26)


### Documentation

* README corto, guías separadas y referencia de negativas ([#10](https://github.com/PabloAlaniz/omnisocial/issues/10)) ([deafd06](https://github.com/PabloAlaniz/omnisocial/commit/deafd06edd6500f627cb6ceb1cbdaead1fd5532d))

## [0.3.0](https://github.com/PabloAlaniz/omnisocial/compare/v0.2.0...v0.3.0) (2026-11-26)


### Features

* descripción y contrato de las redes, publicar, mensajería, operación, sitio de documentación y catorce redes nuevas ([#6](https://github.com/PabloAlaniz/omnisocial/issues/6)) ([984793f](https://github.com/PabloAlaniz/omnisocial/commit/984793f37680267de2fd1fabe72de5ad85f9245a))

## [0.2.0](https://github.com/PabloAlaniz/omnisocial/compare/v0.1.0...v0.2.0) (2026-11-23)


### ⚠ BREAKING CHANGES

* **meta:** MetaConfig se construye solo por nombre y register_system_connection puede devolver Refused.

### Features

* **meta:** modo token, Meta sin app con un usuario de sistema ([#5](https://github.com/PabloAlaniz/omnisocial/issues/5)) ([2d5ce29](https://github.com/PabloAlaniz/omnisocial/commit/2d5ce2990f250def30269f36d12da78af214c22f))


### Documentation

* el README ya no dice que no hay versión publicada ([63ccbcc](https://github.com/PabloAlaniz/omnisocial/commit/63ccbcc552d8868890e602f3723591a07bd36cc3))

## 0.1.0 (2026-11-23)


### Features

* **http:** reintentos con backoff, jitter y Retry-After ([2145c34](https://github.com/PabloAlaniz/omnisocial/commit/2145c34cd8273f3144fb8a00f326e0fb25dc7b98))
* **meta:** moderación, permisos faltantes y borrado de datos ([5109b1f](https://github.com/PabloAlaniz/omnisocial/commit/5109b1f25f28af5803e4fbd1f5fa5979a535e8a2))
* **meta:** proveedor de Meta (login, páginas, Instagram, publicaciones, comentarios, mensajes, métricas y webhooks) ([744e932](https://github.com/PabloAlaniz/omnisocial/commit/744e93237c9a15380f27d0cf5f78c603c7d1d468))
* núcleo genérico (dominio, puertos, casos de uso, almacenes en memoria) ([2046afd](https://github.com/PabloAlaniz/omnisocial/commit/2046afd4da75231da24a7314ae8fdd937ed3ecc0))
* perfiles públicos de cuentas ajenas ([d9523cc](https://github.com/PabloAlaniz/omnisocial/commit/d9523cc824f4ad1d281967444d33d268e75a3915))
* PostgreSQL con tokens cifrados, rutas de Starlette, documentación y CI ([8e156bd](https://github.com/PabloAlaniz/omnisocial/commit/8e156bdcbfc25b954c4ce6b8aa42eeeb1036beea))
* **tiktok:** Login Kit y Display API ([9224295](https://github.com/PabloAlaniz/omnisocial/commit/9224295bd572137ad626f5d9d1d02d976d99d3c7))
* **webhooks:** recibir con omniwebhook (firma, idempotencia y rotación de secreto) ([c15aed6](https://github.com/PabloAlaniz/omnisocial/commit/c15aed610073f21ae66d4ac962600db272c2162d))


### Documentation

* lo aprendido de YouTube, X y LinkedIn ([2573fe7](https://github.com/PabloAlaniz/omnisocial/commit/2573fe74cef3f8d9d40742f3536fc4ac7826765e))
