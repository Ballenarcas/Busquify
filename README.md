# Busquify - Buscador de entidades

Base del proyecto de **Integración e Interoperabilidad (curso 2026-27)**. Implementa un integrador de entidades del Tercer Sector con apariencia de recurso único: un almacén de datos propio, procesos ETL para las tres administraciones (un extractor por fuente), API de carga/búsqueda y una interfaz web con mapa.

## Stack

- **Backend**: Python 3.11+, FastAPI, SQLAlchemy 2, SQLite.
- **ETL**: un extractor por fuente que carga su fichero (CSV/XML/JSON) y aplica su mapping semántico al esquema global Entidad/Localidad/Provincia; validación, reparación e informe de incidencias; conversión UTM → WGS84 y geocodificación con un scraper Selenium sobre la web gps-coordinates.net.
- **Frontend**: HTML/CSS/JS sin build, mapa con OpenLayers.
- **Documentación**: Swagger/OpenAPI en `/docs` y documentos en `docs/`.

## Estructura

```
backend/
  app/
    api/            Endpoints de salud, búsqueda, carga y geocodificación
    aplicacion/            Pipeline, loader, informe y extractores (uno por fuente + comun.py)
    geo/            Conversión UTM -> WGS84 y geocodificador (Selenium sobre coordenadas-gps.com) con caché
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
  demo/             Los tres datasets de la demo (12 registros por fuente)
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
cd backend
python -m app.lanzador        # conversor (8100), wrappers (8101-8103) y API + web (8000)
```

Cada servicio del diagrama de arquitectura es un proceso con su API REST: los wrappers Wrapper_CAN,
Wrapper_CAT y Wrapper_CV sirven los datos de cada fuente en JSON y el conversor de coordenadas
geocodifica con Selenium. La arquitectura (servicios y capas de clean architecture) está en
[`docs/arquitectura.md`](docs/arquitectura.md).

- Interfaz: <http://127.0.0.1:8000>
- Carga de datos: <http://127.0.0.1:8000/load.html>
- Documentación de la API: <http://127.0.0.1:8000/docs>

Copia `.env.example` a `.env` si necesitas cambiar la base de datos o configurar el servicio de coordenadas. La app arranca con el almacén tal como esté: los datos se cargan desde la página de carga (casillas por fuente, botón Cargar) o con la CLI, y el botón «Borrar almacén de datos» lo vacía.

## Cargar datos desde la terminal

Con los servicios en marcha (`python -m app.lanzador`), porque la CLI lee los datos a través de los wrappers:

```powershell
cd backend
python -m app.cli reiniciar                                        # vacía el almacén y carga los 3 datasets
python -m app.cli cargar valenciana ..\data\pruebas\cv_errores.csv  # informe detallado de un fichero
```

La geocodificación abre un navegador (Chrome por defecto) con Selenium, escribe la dirección en https://www.gps-coordinates.net/ y lee la latitud, la longitud y el CP que muestra la página. Requisitos: `pip install -r backend/requirements.txt` (incluye `selenium`) y tener Google Chrome instalado; Selenium Manager descarga solo el driver. Con `GEOCODIFICADOR_NAVEGADOR=edge` o `firefox` se usa otro navegador, y con `GEOCODIFICADOR_HEADLESS=false` se ve la ventana del navegador mientras trabaja.

Con `GEOCODIFICACION_ACTIVA=false` no se abre el navegador: se usa solo la caché de `data/cache/`.

## Tests

```powershell
python -m pytest
```

## Flujo de datos

1. Se sube un fichero por fuente desde el formulario de carga (`POST /api/load/{fuente}`) o con `python -m app.cli`.
2. El **extractor** de la fuente carga el fichero (CSV, XML o JSON) como lista de registros, detecta duplicados, aplica el mapping semántico, valida y repara lo posible (CP, teléfonos, emails, URL, municipios, direcciones) y obtiene las coordenadas (UTM → WGS84 o geocodificación).
3. Las entidades válidas se insertan o actualizan en el almacén (clave `fuente + source_id`).
4. Cada ejecución guarda un informe con totales e incidencias (`GET /api/load/runs`).
5. La búsqueda (`GET /api/search`) consulta el almacén y el frontend pinta los resultados en lista y mapa.

## Fuentes de datos

| Fuente | Formato | Dataset | Fichero |
| --- | --- | --- | --- |
| Canarias | JSON | Registro Regional de Entidades Colaboradoras en la prestación de servicios sociales | `data/raw/canarias/datos-abiertos-csv-segundo-trimestre26.json` |
| Catalunya | XML | Registre d'organitzacions no governamentals per al desenvolupament (ONGD) | `data/raw/catalunya/Entitats_ONGD_pretty.xml` |
| Comunitat Valenciana | CSV | Centros inclusivos de la Comunitat Valenciana | `data/raw/valenciana/entidades_CV.csv` |

Los esquemas inferidos de cada fuente están en `docs/esquemas/`, las hojas de mapping en `docs/mappings/` y el código de cada mapping en `backend/app/aplicacion/extractores/`.

## Estado y siguientes pasos

- [x] Almacén basado en el esquema global.
- [x] Esquemas de las fuentes inferidos (`docs/esquemas/`).
- [x] Mappings semánticos por fuente (`docs/mappings/`).
- [x] Extractores que cargan directamente el CSV/XML/JSON de su fuente, con validación, reparación, duplicados e informe que cuadra.
- [x] Coordenadas y CP por geocodificación (con caché versionada).
- [x] Tests con registros reales y erróneos (`backend/tests/`).
- [ ] Entregable 2: formulario y API de carga y de búsqueda definitivos, mashup con el mapa.

## Notas

- El almacén se crea automáticamente al arrancar (`data/warehouse/busquify.db`).
- La conversión UTM la hace el conversor de coordenadas (servicio HTTP) con `pyproj`.
- Se versionan los tres datasets de referencia; los ficheros subidos por la API de carga se guardan en `data/raw/{fuente}/` pero no se versionan.
- La caché de geocodificación (`data/cache/geocode_web.json`) sí se versiona: con ella, cargar los datasets no abre el navegador.
