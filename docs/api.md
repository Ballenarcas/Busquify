# API de Busquify

Base: `/api`. Documentación interactiva: `/docs` (Swagger) y `/redoc`.

## Sistema

### `GET /api/health`

Devuelve el estado del servicio y de la base de datos.

## Búsqueda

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

Mismos filtros que `/api/search` (sin paginación) y `limit` (1-5000, por defecto 1000). Devuelve una `FeatureCollection` con las entidades que tienen coordenadas. El mapa la usa con `bbox` para mostrar las entidades de la zona visible cuando no hay una búsqueda activa.

## Geocodificación

### `POST /api/geocode/entities/{entity_id}`

Busca la dirección de una entidad en el visor de CartoCiudad (mismo geocodificador y caché que el ETL) y guarda sus coordenadas en `entidades`. Si no encuentra la dirección completa, intenta localizar la localidad. Devuelve `longitud` y `latitud`; responde `404` si la entidad no existe o no se puede localizar.

## Carga

### `POST /api/load`

Carga las fuentes seleccionadas (lo que hace el formulario de carga). Cuerpo JSON:

```json
{"fuentes": ["catalunya", "valenciana", "canarias"]}
```

El extractor de cada fuente lee su dataset de `data/raw/` (`canarias/datos-abiertos-csv-segundo-trimestre26.json`, `catalunya/Entitats_ONGD_pretty.xml`, `valenciana/entidades_CV.csv`) y lo guarda en el almacén. Responde con una **lista de informes, uno por fuente**, con los mismos campos que `POST /api/load/{fuente}`. Si falta el fichero de una fuente, su carga queda `fallida` y el motivo va en `incidencias`. Una lista vacía o una fuente desconocida responden `422`.

### `DELETE /api/load`

Borra el almacén de datos: entidades, localidades, provincias e historial de cargas. Devuelve cuántas filas se han borrado de cada tabla, p. ej. `{"entidades": 28, "localidades": 23, "provincias": 7, "cargas": 3}`.

### `POST /api/load/{fuente}`

`fuente`: `canarias`, `catalunya` o `valenciana`. Cuerpo `multipart/form-data` con el campo `file`.

Guarda el fichero en `data/raw/{fuente}/`, el extractor de la fuente lo carga y lo transforma al esquema global, y se guarda en el almacén. Responde con el informe:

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
