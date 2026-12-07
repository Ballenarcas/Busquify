# API de Busquify

El enunciado pide **5 API**, cada una en su servicio (como si estuvieran en servidores distintos).
Todas publican su documentación interactiva en `/docs` (Swagger) y `/redoc`.

| API | Puerto | Endpoints | Cliente |
| --- | --- | --- | --- |
| Búsqueda | 8001 | `GET /api/search`, `GET /api/search/geojson`, `GET /api/health` | Formulario de búsqueda y mashup del mapa |
| Carga | 8002 | `POST /api/load`, `DELETE /api/load`, `POST /api/load/{fuente}`, `GET /api/load/runs`, `GET /api/health` | Formulario de carga |
| Wrapper_CAN | 8101 | `GET /registros`, `POST /registros` | Extractor CAN (API de carga) |
| Wrapper_CAT | 8102 | `GET /registros`, `POST /registros` | Extractor CAT (API de carga) |
| Wrapper_CV | 8103 | `GET /registros`, `POST /registros` | Extractor CV (API de carga) |

Además, el **conversor de coordenadas** (8100) es un servicio HTTP aparte que usan los extractores:
`GET /coordenadas`, `GET /utm`, `GET /codigo-postal`.

## Sistema

### `GET /api/health` (búsqueda y carga)

Devuelve el estado del servicio y de la base de datos.

## API de búsqueda (:8001)

### `GET /api/search`

| Parámetro | Tipo | Descripción |
| --- | --- | --- |
| `q` | texto | Nombre o parte del nombre. |
| `localidad` | texto | Nombre de localidad (coincidencia parcial, sin distinguir tildes ni mayúsculas: `valencia` encuentra `València`). |
| `provincia` | texto | Nombre de provincia (coincidencia parcial, sin tildes ni mayúsculas). |
| `ambito` | texto | Valor exacto de la enumeración global (`MAYORES`, `INCLUSION_SOCIAL`…). |
| `codigo_postal` | texto | Código postal exacto. |
| `direccion` | texto | Dirección o parte de ella. |
| `fuente` | texto | `canarias`, `catalunya` o `valenciana`. |
| `bbox` | texto | `minLon,minLat,maxLon,maxLat` para filtrar por área del mapa. |
| `page` | entero | Página, desde 1. Por defecto 1. |
| `size` | entero | Tamaño de página, 1-200. Por defecto 20. |

Cada resultado devuelve los atributos de `Entidad` y los códigos y nombres de `Localidad` y `Provincia`, además de `fuente` y `source_id` para trazabilidad.

### `GET /api/search/geojson`

Mismos filtros que `/api/search` (sin paginación) y `limit` (1-20000, por defecto 1000). Devuelve una `FeatureCollection` con las entidades que tienen coordenadas; cada punto lleva nombre, tipo, dirección, CP, localidad, provincia, contacto, web y fuente. El mashup la llama una vez, sin filtros, para pintar todas las entidades cargadas; es independiente de las búsquedas del formulario.

## API de carga (:8002)

### `POST /api/load`

Carga las fuentes seleccionadas (lo que hace el formulario de carga). Cuerpo JSON:

```json
{"fuentes": ["catalunya", "valenciana", "canarias"]}
```

El wrapper de cada fuente sirve su dataset (`canarias/datos-abiertos-csv-segundo-trimestre26.json`, `catalunya/Entitats_ONGD_pretty.xml`, `valenciana/entidades_CV.csv`); el extractor lo transforma y lo guarda en el almacén. Responde con una **lista de informes, uno por fuente**, con los mismos campos que `POST /api/load/{fuente}`. Si falta el fichero de una fuente, su carga queda `fallida` y el motivo va en `incidencias`. Una lista vacía o una fuente desconocida responden `422`.

### `DELETE /api/load`

Borra el almacén de datos: entidades, localidades, provincias e historial de cargas. Devuelve cuántas filas se han borrado de cada tabla, p. ej. `{"entidades": 28, "localidades": 23, "provincias": 7, "cargas": 3}`.

### `POST /api/load/{fuente}`

`fuente`: `canarias`, `catalunya` o `valenciana`. Cuerpo `multipart/form-data` con el campo `file`.

Envía el fichero al wrapper de la fuente (`POST /registros`), que lo devuelve en JSON; el extractor lo transforma al esquema global y se guarda en el almacén. El wrapper no necesita acceso al disco de la API de carga. Responde con el informe:

| Campo | Descripción |
| --- | --- |
| `total` | Registros leídos del fichero. |
| `correctos` | Registros guardados (incluye los reparados). |
| `reparados` | Registros guardados con al menos un valor corregido. |
| `erroneos` | Registros descartados. |
| `duplicados` | Registros repetidos en el fichero (fusionados o ignorados). |
| `incidencias` | Lista de `{source_id, campo, severidad, mensaje}` con severidad `error`, `reparado` o `aviso`. |

Se cumple `total = correctos + erroneos + duplicados`. Recargar el mismo fichero actualiza las entidades sin duplicarlas.

### `GET /api/load/runs`

Historial de cargas, ordenado de más reciente a más antigua. Parámetro `limit` (1-200, por defecto 20).

## Wrappers (:8101, :8102, :8103)

Transformación sintáctica: devuelven los mismos campos y valores que el origen, en JSON.

### `GET /registros`

Registros del dataset de la fuente, que está en el disco del propio wrapper (`data/raw/`). Parámetros
`offset` (desde 0) y `limit` (1-5000, por defecto 500). Responde
`{fuente, fichero, total, offset, limit, registros}`; `404` si el wrapper no tiene el dataset.

### `POST /registros`

Cuerpo `multipart/form-data` con el campo `file`: un fichero de la fuente (JSON, XML o CSV). Devuelve
todos sus registros en JSON, con la misma forma. `422` si el fichero está mal formado.
