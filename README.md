# Busquify - Integrador de entidades del Tercer Sector

**Entrega 1: código + demo.** Integra en un almacén propio las entidades del
Tercer Sector publicadas por tres administraciones (Canarias, Catalunya y
Comunitat Valenciana) mediante un pipeline ETL con mappings semánticos al
esquema global `Entidad` / `Localidad` / `Provincia`.

Esta entrega cubre los wrappers REST de cada fuente, el extractor, la
transformación con validación y reparación, el conversor de coordenadas, el
almacén y el informe de incidencias. La API de carga/consulta, el formulario
web y el mapa quedan para la entrega 2. La arquitectura está explicada en
[`docs/arquitectura.md`](docs/arquitectura.md).

## Stack

- **Python 3.11+**, SQLAlchemy 2 y SQLite como almacén.
- **Wrappers REST** (FastAPI): Wrapper_CAN (JSON), Wrapper_CAT (XML -> JSON) y
  Wrapper_CV (CSV -> JSON).
- **Conversor de coordenadas** (FastAPI): UTM -> WGS84 con `pyproj` y
  geocodificación de direcciones con Selenium sobre coordenadas-gps.com.
- **ETL**: extractores HTTP, mappings por alias, validación/reparación e
  informe de incidencias.
- **CLI** de demostración: `python -m app.cli`.

## Estructura

```
backend/
  app/
    cli.py            Demo del ETL: carga datasets y muestra el informe
    servicios.py      Arranca los tres wrappers y el conversor
    wrappers/         Wrapper_CAN / Wrapper_CAT / Wrapper_CV (FastAPI)
    conversor/        Conversor de coordenadas y geocodificador (FastAPI + Selenium)
    config.py         Configuración por variables de entorno
    db.py             Motor y sesión SQLite
    models.py         Esquema del almacén (entidades, localidades, provincias, cargas)
    etl/
      extractors/     Clientes HTTP de los wrappers y lectores JSON / XML / CSV
      mappings.py     Alias de campo por fuente y enumeración de ámbitos
      transform.py    Fila origen -> registro del esquema global
      loader.py       Upsert por (fuente, source_id)
      pipeline.py     Orquestación, métricas y registro de cargas
      detect.py       Detección automática de la fuente por cabecera
      report.py       Incidencias y resumen de ejecución
    geo/              Cliente HTTP del conversor de coordenadas
  tests/              Tests de extractores, transformación, pipeline y genéricos
data/
  raw/                Datasets originales por fuente (no versionados)
  warehouse/          Base de datos SQLite generada
demo/                 Datasets para la demo (errores/ con fallos de cada fuente)
docs/                 Arquitectura, esquema global y guion de la demo
```

## Puesta en marcha

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend\requirements.txt
cd backend
python -m app.servicios          # en otra terminal: wrappers + conversor
python -m app.cli --todas
```

`--todas` carga el primer dataset válido de `data/raw/{fuente}/`. Los datasets no
se versionan: copia los ficheros originales en `data/raw/canarias/`,
`data/raw/catalunya/` y `data/raw/valenciana/`.

## Uso del CLI

```powershell
# Carga un dataset indicando la fuente
python -m app.cli --fuente canarias --fichero ..\datos\entidades.json

# Detecta la fuente por la cabecera (JSON, XML o CSV, con o sin acentos)
python -m app.cli --fichero ..\datos\otra_administracion.csv

# Una carga por fuente desde data/raw/, empezando con el almacén vacío
python -m app.cli --todas --reiniciar

# Geocodifica hasta 20 entidades sin coordenadas (requiere navegador)
python -m app.cli --fuente catalunya --geocodificar 20

# Estado del almacén, historial de las últimas cargas y muestra de entidades
python -m app.cli --resumen --muestra 6
```

Los ficheros de `demo/` son datos sintéticos para enseñar el comportamiento
genérico del pipeline (cabeceras alternativas, incidencias y ambigüedad). El
guion completo de la demo está en [`docs/demo.md`](docs/demo.md).

Cada ejecución imprime el número de registros leídos, entidades correctas,
reparaciones y descartes, además de las primeras incidencias. El informe
completo queda guardado en la tabla `cargas`.

## Mappings genéricos

Los datasets de una misma administración no siempre traen las mismas cabeceras
(`Código Postal`, `codigo_postal`, `C.P.`, `codi_postal`...). Por eso:

- Los nombres de campo se normalizan antes de compararlos: sin acentos, en
  minúsculas y con `_` como separador (`app/etl/keys.py`).
- `app/etl/mappings.py` declara alias específicos por fuente y hereda los
  genéricos; añadir una variante nueva es añadir una cadena a la lista.
- `app/etl/extractors/formats.py` acepta BOM, UTF-8 o cp1252, JSON en lista,
  objeto envoltorio o JSON Lines, XML con o sin namespace y CSV con `,`, `;`,
  `|` o tabulador.
- `app/etl/detect.py` identifica la fuente comparando la cabecera con los alias
  (los exclusivos pesan más) y pide `--fuente` si hay ambigüedad.

## Normalizaciones y validaciones

El catálogo completo (qué se comprueba, severidad y si se repara) está en
[`docs/arquitectura.md`](docs/arquitectura.md#5-catálogo-de-incidencias). En resumen:
CP a 5 dígitos, provincia derivada del CP reparado o del INE municipal con aviso
si no coinciden, ámbito a la enumeración con rastro del valor original,
coordenadas dentro de la comunidad de la fuente (intercambiadas se reparan),
teléfonos y emails válidos, duplicados exactos y probables en cada carga.

## Tests

```powershell
python -m pytest
```

La batería cubre extractores, transformación, pipeline idempotente y casos
genéricos (cabeceras con acentos, CSV con BOM, XML con namespace, JSON Lines,
detección de fuente y ambigüedad).

## Estado

- [x] Wrappers REST por fuente y extractores HTTP.
- [x] Mappings semánticos con alias y enumeración de ámbitos.
- [x] Almacén SQLite con el esquema global y upsert por clave natural.
- [x] Validación, reparación e informe de incidencias (`error`, `reparado`, `aviso`).
- [x] Conversor de coordenadas (UTM y geocodificación) como servicio.
- [ ] Entrega 2: API de carga y consulta, formulario web y mapa.
