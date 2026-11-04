# Arquitectura (Entrega 1)

## Vista general

```
  data/raw/{fuente}/            (datasets originales: JSON, XML, CSV)
          |
          v
  +-----------------+     +-----------------------+
  |  Extractores    | --> |  Detección de fuente  |
  |  JSON/XML/CSV   |     |  por cabecera         |
  +-----------------+     +-----------------------+
          |
          v
  +-------------------------------------------------+
  |  Transformación                                 |
  |  alias -> esquema global, normalización,        |
  |  reparación de CP, provincia y coordenadas      |
  +-------------------------------------------------+
          |
          v
  +-------------------------------------------------+
  |  Loader: upsert por (fuente, source_id)         |
  +-------------------------------------------------+
          |
          v
  +-------------------------------------------------+
  |  Almacén SQLite                                 |
  |  entidades / localidades / provincias / cargas  |
  +-------------------------------------------------+
          |
          v
  +-------------------------------------------------+
  |  Informe: total, correctos, reparados, errores  |
  |  e incidencias; historial en `cargas`           |
  +-------------------------------------------------+
```

## Componentes

- **Extractores** (`app/etl/extractors/`): leen el fichero original sin asumir
  cabeceras, codificación ni formato. El formato (JSON, XML o CSV) se detecta del
  contenido, de forma independiente de la fuente, cuyo único papel es aportar el
  mapping semántico. JSON admite lista, objeto envoltorio y JSON Lines; XML
  ignora namespaces y localiza la etiqueta de registro; CSV detecta delimitador
  y codificación. El detalle está en `formats.py`.
- **Detección de fuente** (`app/etl/detect.py`): compara las cabeceras con los
  alias de cada mapping y elige la fuente con mayor puntuación. Los alias
  compartidos pesan menos que los exclusivos; si hay empate se pide `--fuente`.
- **Mappings** (`app/etl/mappings.py`): cada atributo del esquema global tiene
  una lista ordenada de alias. Los alias de la fuente preceden a los genéricos y
  se deduplican por su forma normalizada.
- **Transformación** (`app/etl/transform.py`): convierte una fila en un registro
  `Entidad`, repara el código postal, deriva la provincia del CP o del código
  municipal, convierte coordenadas UTM a WGS84 y normaliza URL, contacto y
  ámbito. Registra cada corrección como incidencia `reparado` y cada dato
  ausente relevante como `aviso`.
- **Loader** (`app/etl/loader.py`): hace *upsert* por la clave natural
  `(fuente, source_id)` y mantiene los catálogos de localidades y provincias.
  Si la fuente no trae código de entidad, se usa el identificador interno.
- **Pipeline** (`app/etl/pipeline.py`): recorre los registros, aplica la
  transformación y guarda el informe. Nunca aborta por una fila inválida.
- **CLI** (`app/cli.py`): demo reproducible del pipeline, sin API ni frontend.

## Decisiones

- **SQLite** como almacén: no requiere servidor y el modelo SQLAlchemy permite
  migrar a PostgreSQL cambiando `DATABASE_URL`.
- **Identificador natural** `(fuente, source_id)`: recargar un dataset actualiza
  en vez de duplicar.
- **Mappings por alias**: los ficheros de una administración cambian de
  cabecera entre trimestres; los alias evitan tocar el código por cada variante.
- **Incidencias por registro**: se descarta lo irrecuperable, se repara lo
  posible y queda traza en el informe y en `cargas`.
- **Detección automática**: permite incorporar un dataset nuevo sin conocer de
  antemano su origen, con `--fuente` como escape cuando el esquema es ambiguo.

## Ejecución prevista

1. Durante el desarrollo y la demo: `python -m app.cli --todas` (o `--fichero`).
2. En la entrega 2, la API de carga invocará `run_pipeline` con el fichero
   subido; el CLI se mantiene como herramienta de operación y para programar
   cargas periódicas.
