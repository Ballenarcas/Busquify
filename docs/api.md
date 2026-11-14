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
| `localidad` | texto | Nombre de localidad (coincidencia parcial). |
| `provincia` | texto | Nombre de provincia (coincidencia parcial). |
| `ambito` | texto | Valor de la enumeración global. |
| `codigo_postal` | texto | Código postal exacto. |
| `direccion` | texto | Dirección o parte de ella. |
| `fuente` | texto | `canarias`, `catalunya` o `valenciana`. |
| `bbox` | texto | `minLon,minLat,maxLon,maxLat` para filtrar por área del mapa. |
| `page` | entero | Página, desde 1. Por defecto 1. |
| `size` | entero | Tamaño de página, 1-200. Por defecto 20. |

Cada resultado devuelve los atributos de `Entidad` y los códigos y nombres de `Localidad` y `Provincia`, además de `fuente` y `source_id` para trazabilidad.

### `GET /api/search/geojson`

Mismos filtros que `/api/search` (sin paginación) y `limit` (1-5000, por defecto 1000). Devuelve una `FeatureCollection` con las entidades que tienen coordenadas.

## Geocodificación

### `POST /api/geocode/entities/{entity_id}`

Busca la dirección de una entidad en OpenStreetMap y guarda sus coordenadas en `entidades`. Si no encuentra la dirección completa, intenta localizar la localidad. Devuelve `longitud` y `latitud`; responde `404` si la entidad no existe o no se puede localizar.

## Carga

### `POST /api/load/{fuente}`

`fuente`: `canarias`, `catalunya` o `valenciana`. Cuerpo `multipart/form-data` con el campo `file`.

Guarda el fichero en `data/raw/{fuente}/`, lo pasa por el wrapper y el extractor de la fuente y carga el almacén. Responde con el informe:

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

## Wrappers

### `POST /api/wrappers/{fuente}`

Convierte un fichero de la fuente a JSON **sin interpretar sus valores** (transformación sintáctica). Cuerpo `multipart/form-data` con el campo `file`.

| Fuente | Entrada | Salida |
| --- | --- | --- |
| `valenciana` | CSV (UTF-8, separador `,`) | Un objeto por fila, con las columnas del CSV como claves. |
| `catalunya` | XML `<registre_ongd><entitat>…` | Un objeto por `<entitat>`, con los elementos hijos como claves. |
| `canarias` | JSON (lista de objetos) | La misma lista, tras comprobar su estructura. |

Las celdas o elementos vacíos se devuelven como `null`. Responde `404` si la fuente no existe y `422` si el fichero no se puede leer.
