# Cómo se publica una versión

Para quien mantiene el proyecto: cómo sale una versión a PyPI y qué la acompaña. Lo que cambió en cada
versión está en el [CHANGELOG](https://github.com/PabloAlaniz/omnisocial/blob/main/CHANGELOG.md).

## El circuito

1. Cada commit en `main` sigue [Conventional Commits](https://www.conventionalcommits.org/es/).
2. El workflow [`release.yml`](https://github.com/PabloAlaniz/omnisocial/blob/main/.github/workflows/release.yml) mantiene abierto un pull request
   con la próxima versión y el CHANGELOG, calculados a partir de esos commits.
3. Integrar ese pull request crea el tag y la versión en GitHub.
4. El mismo workflow arma el paquete desde ese tag (después de correr lint, tipos, contratos y tests) y
   lo publica en PyPI.

La versión se escribe en un solo lugar (`.release-please-manifest.json`) y la herramienta la copia a
`pyproject.toml` y `uv.lock`. Antes de la 1.0, un `feat` sube la versión menor y un `fix`, la de parche.

## Qué acompaña a cada versión

- **Una atestación de origen**: una firma de que el paquete salió de este workflow, en este repositorio y
  en ese commit. PyPI recibe la suya al publicar, y los archivos de la versión en GitHub llevan otra. Se
  comprueba con `gh attestation verify omnisocial-X.Y.Z-py3-none-any.whl --repo PabloAlaniz/omnisocial`.
- **La lista de componentes** (`omnisocial.cdx.json`, en formato CycloneDX): de qué depende el paquete
  con todos sus extras, con las versiones exactas con que se probó. Va adjunta a la versión en GitHub.

Además, [`scorecard.yml`](https://github.com/PabloAlaniz/omnisocial/blob/main/.github/workflows/scorecard.yml) publica cada semana la puntuación de
prácticas de seguridad del repositorio, y Dependabot propone las actualizaciones de dependencias y de
acciones. Las acciones van fijadas por commit.

En cada pull request corren además dos revisiones de seguridad:

- **Análisis estático** ([`codeql.yml`](https://github.com/PabloAlaniz/omnisocial/blob/main/.github/workflows/codeql.yml)):
  CodeQL sigue los datos que entran de afuera a través del código, y mira también los workflows.
- **Fuzzing** ([`fuzz.yml`](https://github.com/PabloAlaniz/omnisocial/blob/main/.github/workflows/fuzz.yml)):
  los arneses de `fuzz/` le tiran entradas al azar a lo que parsea nombres de cuenta, avisos y el
  `signed_request` de Meta, y fallan si aparece una excepción que no sea la documentada.

Tres puntos de la puntuación quedan bajos a sabiendas. *Code-Review* y parte de *Branch-Protection* piden
que otra persona apruebe cada cambio, y hoy el proyecto tiene un solo mantenedor: exigirlo sería no poder
integrar nada. *Maintained* no puntúa hasta que el repositorio cumpla 90 días.

La configuración del repositorio que esto necesita:

| Dónde | Qué |
|---|---|
| GitHub, *Settings → Code security* | Activar *Code scanning*, que es donde Scorecard deja sus resultados |
| GitHub, *Settings → Rules → Rulesets* | El ruleset `main`: cambios solo por pull request, CI obligatoria y con la rama al día, conversaciones resueltas, sin force-push ni borrado. Es lo que más pesa en la puntuación |

## Publicación de confianza

Ningún token de publicación está guardado en el repositorio: PyPI comprueba, con una credencial de corta
vida que emite GitHub, que quien publica es este workflow en este repositorio.

| Dónde | Qué |
|---|---|
| GitHub, *Settings → Actions → General* | Permitir que GitHub Actions cree pull requests; sin eso, release-please no puede abrir el de la versión |
| GitHub, *Settings → Environments* | El entorno `pypi`, sin aprobación manual |
| PyPI, *Publishing* | El publicador de confianza del proyecto `omnisocial`: este repositorio, workflow `release.yml`, entorno `pypi`. Antes de la primera versión se carga como publicador pendiente |
