# Busquify - Buscador de entidades

Base del proyecto de **Integración e Interoperabilidad (curso 2026-27)**. Implementa un integrador de entidades del Tercer Sector con apariencia de recurso único: un almacén de datos propio, procesos ETL para las tres administraciones, wrappers por fuente, API de carga/búsqueda y una interfaz web con mapa.

## Stack

- **Backend**: Python 3.11+, FastAPI, SQLAlchemy 2, SQLite.
- **ETL**: un wrapper por fuente (CSV/XML/JSON → JSON) y un extractor por fuente con su mapping semántico al esquema global Entidad/Localidad/Provincia; validación, reparación e informe de incidencias; conversión UTM → WGS84 y geocodificación con Nominatim.
- **Frontend**: HTML/CSS/JS sin build, mapa con OpenLayers.
- **Documentación**: Swagger/OpenAPI en `/docs` y documentos en `docs/`.

## Estructura

```
backend/
  app/
    api/            Endpoints de salud, búsqueda, carga y wrappers
    etl/            Pipeline, loader, informe y extractores (uno por fuente + comun.py)
    wrappers/       Wrappers: formato de cada fuente -> JSON
    geo/            Conversión UTM -> WGS84 y geocodificador con caché
    cli.py          Reiniciar el almacén y cargar ficheros desde la terminal
    config.py       Configuración por variables de entorno
    db.py           Motor y sesión de SQLAlchemy
    models.py       Esquema del almacén de datos
    schemas.py      Contratos Pydantic de la API
    main.py         Aplicación FastAPI y servido del frontend
  tests/            Tests de API, transformación y pipeline
frontend/           Interfaz de búsqueda y de carga
data/
  raw/              Datasets originales por fuente
  ref/              Tabla de municipios del INE (1-1-2026)
  cache/            Caché de geocodificación (versionada)
  pruebas/          Ficheros con errores a propósito para la demo
  warehouse/        Base de datos SQLite generada
docs/
  esquemas/         Esquemas inferidos de las fuentes (XSD, JSON Schema, CSV)
  mappings/         Hojas de mapping semántico (plantilla de la asignatura)
  arquitectura.md, esquema-global.md, api.md, demo.md
```

## Puesta en marcha

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend\requirements.txt
uvicorn app.main:app --reload --app-dir backend
```

- Interfaz: <http://127.0.0.1:8000>
- Carga de datos: <http://127.0.0.1:8000/load.html>
- Documentación de la API: <http://127.0.0.1:8000/docs>

Copia `.env.example` a `.env` si necesitas cambiar la base de datos o configurar el servicio de coordenadas. En el primer arranque se cargan automáticamente los tres datasets incluidos en `data/raw/` si la base está vacía.

## Cargar datos desde la terminal

```powershell
cd backend
python -m app.cli reiniciar                                        # vacía el almacén y carga los 3 datasets
python -m app.cli cargar valenciana ..\data\pruebas\cv_errores.csv  # informe detallado de un fichero
```

Con `GEOCODIFICACION_ACTIVA=false` no se hace ninguna petición a Nominatim: se usa solo la caché de `data/cache/`.

## Tests

```powershell
python -m pytest
```

## Flujo de datos

1. Se sube un fichero por fuente desde el formulario de carga (`POST /api/load/{fuente}`) o con `python -m app.cli`.
2. El **wrapper** de la fuente convierte el fichero (CSV, XML o JSON) a JSON sin interpretar los valores.
3. El **extractor** de la fuente detecta duplicados, aplica el mapping semántico, valida y repara lo posible (CP, teléfonos, emails, URL, municipios, direcciones) y obtiene las coordenadas (UTM → WGS84 o geocodificación).
4. Las entidades válidas se insertan o actualizan en el almacén (clave `fuente + source_id`).
5. Cada ejecución guarda un informe con totales e incidencias (`GET /api/load/runs`).
6. La búsqueda (`GET /api/search`) consulta el almacén y el frontend pinta los resultados en lista y mapa.

## Fuentes de datos

| Fuente | Formato | Dataset | Fichero |
| --- | --- | --- | --- |
| Canarias | JSON | Registro Regional de Entidades Colaboradoras en la prestación de servicios sociales | `data/raw/canarias/datos-abiertos-csv-segundo-trimestre26.json` |
| Catalunya | XML | Registre d'organitzacions no governamentals per al desenvolupament (ONGD) | `data/raw/catalunya/Entitats_ONGD_pretty.xml` |
| Comunitat Valenciana | CSV | Centros inclusivos de la Comunitat Valenciana | `data/raw/valenciana/entidades_CV.csv` |

Los esquemas inferidos de cada fuente están en `docs/esquemas/`, las hojas de mapping en `docs/mappings/` y el código de cada mapping en `backend/app/etl/extractors/`.

## Estado y siguientes pasos

- [x] Almacén basado en el esquema global.
- [x] Esquemas de las fuentes inferidos (`docs/esquemas/`).
- [x] Mappings semánticos por fuente (`docs/mappings/`).
- [x] Wrappers CSV/XML/JSON → JSON con API propia.
- [x] Extractores con validación, reparación, duplicados e informe que cuadra.
- [x] Coordenadas y CP por geocodificación (con caché versionada).
- [x] Tests con registros reales y erróneos (`backend/tests/`).
- [ ] Entregable 2: formulario y API de carga y de búsqueda definitivos, mashup con el mapa.

## Notas

- El almacén se crea automáticamente al arrancar (`data/warehouse/busquify.db`).
- La conversión UTM usa `pyproj` o, si se configura `COORDINATES_SERVICE_URL`, un servicio HTTP externo.
- Se versionan los tres datasets de referencia; los ficheros subidos por la API de carga se guardan en `data/raw/{fuente}/` pero no se versionan.
- La caché de geocodificación (`data/cache/geocode.json`) sí se versiona: con ella, cargar los datasets no hace peticiones a Nominatim.
