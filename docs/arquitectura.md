# Arquitectura

## Vista general

Cada fuente tiene un **extractor**, que carga directamente su fichero (CSV, XML o JSON), aplica el mapping al esquema global y entrega las entidades al loader. No hay wrappers intermedios: la lectura del formato es el primer paso del propio extractor (`cargar`).

```
  data/raw/canarias/*.json   data/raw/catalunya/*.xml   data/raw/valenciana/*.csv
            |                          |                          |
   +--------v--------+        +--------v--------+        +--------v--------+
   |  Extractor CAN  |        |  Extractor CAT  |        |  Extractor CV   |   cargar(): lee el fichero
   |  cargar: JSON   |        |  cargar: XML    |        |  cargar: CSV    |   -> lista de diccionarios
   |  mapping_CAN    |        |  mapping_CAT    |        |  mapping_CV     |   extraer(): mapping + validación
   +--------+--------+        +--------+--------+        +--------+--------+   + reparación + informe
            |                          |                          |
            |        comun.py (validaciones y reparaciones compartidas)
            |        tabla INE de municipios (data/ref/municipios.csv)
            |        geocodificador Nominatim + caché (data/cache/geocode.json)
            |        conversor UTM -> WGS84 (pyproj)
            +--------------------------+--------------------------+
                                       |
                              +--------v--------+
                              |  Loader (upsert |
                              |  fuente+id)     |
                              +--------+--------+
                                       |
                         +-------------v--------------+
                         |  Almacén SQLite            |
                         |  entidades, localidades,   |
                         |  provincias, cargas        |
                         +-------------+--------------+
                                       |
                 +---------------------v----------------------+
                 |  API FastAPI: /api/search, /api/load       |
                 |                  ->  Frontend (mapa)       |
                 +--------------------------------------------+
```

## Componentes

| Componente | Código | Responsabilidad |
| --- | --- | --- |
| Extractores | `backend/app/etl/extractors/{canarias,catalunya,valenciana}.py` | Un extractor por fuente. `cargar(path)` lee el fichero de origen como lista de diccionarios **sin interpretar valores** (`_U`, `zero@gva.es` o los textos sin espacios pasan tal cual). `extraer(registro)` aplica **su** mapping (las hojas de `docs/mappings/`), valida, repara y registra incidencias. |
| Funciones comunes | `backend/app/etl/extractors/comun.py` | Limpieza de texto, CP, teléfonos, email, URL, tabla de provincias, búsqueda de municipios en la tabla del INE. |
| Duplicados | `Extractor.preparar()` | Detecta registros con la misma clave en el fichero. Canarias fusiona las filas (misma entidad en varias subáreas); el resto conserva la primera. |
| Geocodificación | `backend/app/geo/geocoder.py` | Coordenadas de CAN y CAT y CP de CAN y CV con Nominatim. 1 petición/s, caché persistente, descarte de resultados de otra provincia o de otro municipio. |
| Conversor de coordenadas | `backend/app/geo/coordinates.py` | UTM ETRS89 (EPSG:258xx) → WGS84 con `pyproj`, o mediante un servicio HTTP configurable (`COORDINATES_SERVICE_URL`). |
| Pipeline | `backend/app/etl/pipeline.py` | `cargar` → `preparar` → `extraer` por registro → loader. Cuenta correctos, reparados, erróneos y duplicados y guarda el informe en `cargas`. |
| Loader | `backend/app/etl/loader.py` | *Upsert* por `(fuente, source_id)`: recargar actualiza en lugar de duplicar. Busca o crea la provincia (por nombre) y la localidad (por nombre y provincia). **Los tres códigos los autogenera la base de datos.** |
| API y frontend | `backend/app/api/`, `frontend/` | Búsqueda, carga y mapa (ver `docs/api.md`). |

## Severidad de las incidencias

| Severidad | Significado | Efecto en el informe |
| --- | --- | --- |
| `error` | El registro no se puede usar (sin nombre, sin identificador, de otra comunidad). | Se descarta y cuenta como erróneo. |
| `reparado` | Un valor estaba mal y se ha corregido. | Se guarda y cuenta como correcto y como reparado. |
| `aviso` | Falta información o hay algo sospechoso, pero el registro es usable. | Se guarda y cuenta como correcto. |

El informe siempre cumple `total = correctos + erróneos + duplicados`.

## Decisiones

- **Sin wrappers: el extractor carga el fichero.** Indicación del profesor: no hacen falta wrappers separados. Aun así, dentro del extractor se mantienen separadas la lectura (`cargar`, que no interpreta valores) y el mapping (`extraer`). Decidir que `_U` significa "sin dato" es semántica y se hace en `extraer`.
- **Un extractor por fuente** en lugar de un transformador genérico: cada hoja de mapping se corresponde con un fichero de código.
- **Tablas de referencia oficiales.** P.nombre sale siempre de la tabla de provincias del INE, para que sea igual en todas las fuentes. Los municipios de Catalunya se restauran con la relación de municipios del INE (1 de enero de 2026).
- **Geocodificación en la carga, no al consultar.** Las coordenadas quedan en el almacén y la caché versionada hace que las recargas no dependan de la red.
- **El pipeline nunca aborta por un registro.** Descarta lo irrecuperable, repara lo posible y deja traza de todo.
- **SQLite** como almacén: no necesita servidor. SQLAlchemy permite pasar a PostgreSQL cambiando `DATABASE_URL`.
