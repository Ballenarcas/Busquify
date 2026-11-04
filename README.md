# Busquify - Integrador de entidades del Tercer Sector

**Entrega 1: código + demo.** Integra en un almacén propio las entidades del
Tercer Sector publicadas por tres administraciones (Canarias, Catalunya y
Comunitat Valenciana) mediante un pipeline ETL con mappings semánticos al
esquema global `Entidad` / `Localidad` / `Provincia`.

Esta entrega cubre el extractor, la transformación, el almacén y el informe de
incidencias. La API de carga/consulta, el formulario web y los wrappers de
consulta directa quedan para la entrega 2.

## Stack

- **Python 3.11+**, SQLAlchemy 2 y SQLite como almacén.
- **ETL**: extractores JSON (Canarias), XML (Catalunya) y CSV (Comunitat
  Valenciana), mappings por alias, conversión UTM -> WGS84 con `pyproj`,
  validación/reparación e informe de incidencias.
- **CLI** de demostración: `python -m app.cli`.

## Estructura

```
backend/
  app/
    cli.py            Demo del ETL: carga datasets y muestra el informe
    config.py         Configuración por variables de entorno
    db.py             Motor, sesión y migración del esquema SQLite
    models.py         Esquema del almacén (entidades, localidades, provincias, cargas)
    etl/
      extractors/     Lectores genéricos JSON / XML / CSV
      mappings.py     Alias de campo por fuente y enumeración de ámbitos
      transform.py    Fila origen -> registro del esquema global
      loader.py       Upsert por (fuente, source_id)
      pipeline.py     Orquestación, métricas y registro de cargas
      detect.py       Detección automática de la fuente por cabecera
      report.py       Incidencias y resumen de ejecución
    geo/              Conversión UTM -> WGS84
  tests/              Tests de extractores, transformación, pipeline y genéricos
data/
  raw/                Datasets originales por fuente (no versionados)
  warehouse/          Base de datos SQLite generada
demo/                 Datasets sintéticos para la demo
docs/                 Arquitectura, esquema global y guion de la demo
```

## Puesta en marcha

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend\requirements.txt
cd backend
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

## Normalizaciones aplicadas

- **Código postal**: se conservan los dígitos y se completa a 5 posiciones; si
  se corrige se registra como `reparado`.
- **Provincia**: se toma del origen o se deriva del CP / código INE municipal
  con la tabla de provincias; si solo hay nombre se resuelve el código.
- **Coordenadas**: latitud/longitud directas o conversión UTM -> WGS84 (huso del
  origen, por defecto el de cada fuente). La conversión se registra como
  `reparado`.
- **Ámbito**: se mapea a la enumeración oficial; si no hay correspondencia se
  usa `INCLUSION_SOCIAL`.
- **URL y contacto**: se añade `https://` si falta el esquema y se concatenan
  teléfonos y correos sin duplicados.
- **Upsert**: la clave natural `(fuente, source_id)` evita duplicados al
  recargar un dataset.

## Tests

```powershell
python -m pytest
```

La batería cubre extractores, transformación, pipeline idempotente y casos
genéricos (cabeceras con acentos, CSV con BOM, XML con namespace, JSON Lines,
detección de fuente y ambigüedad).

## Estado

- [x] Extractores genéricos para JSON, XML y CSV.
- [x] Mappings semánticos con alias y enumeración de ámbitos.
- [x] Almacén SQLite con esquema global y upsert por clave natural.
- [x] Informe de incidencias (`error`, `reparado`, `aviso`) e historial de cargas.
- [x] Detección automática de la fuente y CLI de demo.
- [ ] Entrega 2: API de carga y consulta, formulario web y mapas.
- [ ] Entrega 2: wrappers de consulta directa a cada fuente.
- [ ] Añadir geocodificación de direcciones sin coordenadas.
