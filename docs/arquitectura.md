# Arquitectura

## Vista general

```
                 +----------------------------------------------+
                 |                  Frontend                    |
                 |  index.html (búsqueda + mapa)                |
                 |  load.html  (carga de datasets)              |
                 +---------------------+------------------------+
                                       | HTTP/JSON
                 +---------------------v------------------------+
                 |               API FastAPI                    |
                 |  /api/search      /api/load/{fuente}         |
                 |  /api/load/runs   /api/wrappers/{fuente}     |
                 +--------+---------------------+---------------+
                          |                     |
          +---------------v-----------+   +-----v------------------+
          |   Almacén de datos        |   |   Wrappers por fuente  |
          |   SQLite (entidades,      |   |   Canarias / Catalunya |
          |   cargas)                 |   |   Comunitat Valenciana |
          +---------------^-----------+   +------------------------+
                          |
          +---------------v---------------------------+
          |              Pipeline ETL                 |
          |  Extractor -> Transform -> Loader         |
          |  Canarias (JSON)                          |
          |  Catalunya (XML)                          |
          |  Comunitat Valenciana (CSV)               |
          +---------------^---------------------------+
                          |
          +---------------v---------------------------+
          |  data/raw/{fuente}/  (datasets originales)|
          +-------------------------------------------+
```

## Componentes

- **Frontend**: formulario de búsqueda con filtros y mapa OpenLayers; formulario de carga con informe de resultados e historial. Consume la API mediante `fetch` y rutas relativas `/api`.
- **API de búsqueda**: filtros por nombre, municipio, provincia, comunidad, tipo, CP, calle, fuente y `bbox` geográfico. Devuelve resultados paginados y un endpoint GeoJSON para el mapa.
- **API de carga**: recibe el fichero original por `multipart/form-data`, lo guarda en `data/raw/{fuente}/` y lanza el pipeline ETL. Devuelve el informe y conserva el historial en la tabla `cargas`.
- **Extractores**: leen cada formato (JSON, XML, CSV) y generan diccionarios de filas. `CanariasExtractor`, `CatalunyaExtractor` y `ValencianaExtractor`.
- **Transformación**: aplica `MAPPINGS` (alias de campos por fuente), normaliza textos, fechas, CIF, CP y coordenadas. Registra incidencias de tipo `error`, `reparado` o `aviso`.
- **Loader**: hace *upsert* por la clave natural `(fuente, source_id)`, de modo que recargar un dataset actualiza en lugar de duplicar.
- **Wrappers**: plantillas para consultar las fuentes en línea. En esta base devuelven `501 Not Implemented` hasta completar la integración real.
- **Conversor de coordenadas**: `utm_to_wgs84` acepta EPSG:258xx mediante `pyproj` o delega en un servicio HTTP configurable.

## Decisiones

- **SQLite** para el almacén: no requiere servidor y facilita el desarrollo; el modelo SQLAlchemy permite migrar a PostgreSQL cambiando `DATABASE_URL`.
- **Identificador natural** `(fuente, source_id)`: evita duplicados entre recargas sin depender de autoincrementales.
- **Incidencias por registro**: el pipeline nunca aborta por una fila inválida; descarta lo irrecuperable y repara lo posible, dejando traza.
- **Sin build de frontend**: OpenLayers por CDN para centrar el esfuerzo en integración e interoperabilidad.
- **Documentación viva**: Swagger (`/docs`) se genera desde los modelos Pydantic.

## Despliegue previsto

1. Servir la API con `uvicorn` detrás de un proxy inverso.
2. Servir el frontend estático desde el mismo origen (ya lo hace FastAPI) o desde un CDN.
3. Programar las cargas ETL mediante un cron o un planificador externo que invoque `POST /api/load/{fuente}`.
4. Si el almacén crece o hay concurrencia, cambiar a PostgreSQL.
