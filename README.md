# Busquify - Buscador de entidades

Base del proyecto de **Integración e Interoperabilidad (curso 2026-27)**. Implementa un integrador de entidades del Tercer Sector con apariencia de recurso único: un almacén de datos propio, procesos ETL para las tres administraciones (un extractor por fuente), API de carga/búsqueda y una interfaz web con mapa.

## Stack

- **Backend**: Python 3.11+, FastAPI, SQLAlchemy 2, SQLite.
- **ETL**: un extractor por fuente que carga su fichero (CSV/XML/JSON) y aplica su mapping semántico al esquema global Entidad/Localidad/Provincia; validación, reparación e informe de incidencias; conversión UTM → WGS84 y geocodificación con scrapers Selenium sobre el visor de CartoCiudad (y gps-coordinates.net para el CP de la Comunitat Valenciana).
- **Frontend**: HTML/CSS/JS sin build, mapa con OpenLayers.
- **Documentación**: Swagger/OpenAPI en `/docs` y documentos en `docs/`.

## Estructura

```
backend/
  app/
    api/            Endpoints de salud, búsqueda, carga y geocodificación
    aplicacion/            Pipeline, loader, informe y extractores (uno por fuente + comun.py)
    servicios/conversor/  Conversión UTM -> WGS84 y geocodificador (Selenium sobre el visor de CartoCiudad;
                    gps-coordinates.net solo para el CP inverso), sin caché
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
  cache/            Caché de los ámbitos clasificados con IA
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
python -m app.lanzador        # web (8000), APIs de búsqueda (8001) y carga (8002), conversor (8100) y wrappers (8101-8103)
```

Cada servicio del diagrama de arquitectura es un proceso con su API REST, como si estuviera en un
servidor distinto. Son las **5 API** del enunciado (búsqueda, carga y un wrapper por fuente) más el
conversor de coordenadas, que geocodifica con Selenium. La arquitectura (servicios y capas de clean
architecture) está en [`docs/arquitectura.md`](docs/arquitectura.md).

| Servicio | Dirección |
| --- | --- |
| Web: búsqueda y mapa | <http://127.0.0.1:8000> |
| Web: carga de datos | <http://127.0.0.1:8000/load.html> |
| API de búsqueda | <http://127.0.0.1:8001/docs> |
| API de carga | <http://127.0.0.1:8002/docs> |
| Wrapper_CAN · Wrapper_CAT · Wrapper_CV | <http://127.0.0.1:8101/docs> · <http://127.0.0.1:8102/docs> · <http://127.0.0.1:8103/docs> |
| Conversor de coordenadas | <http://127.0.0.1:8100/docs> |

Copia `.env.example` a `.env` si necesitas cambiar la base de datos o configurar el servicio de coordenadas. La app arranca con el almacén tal como esté: los datos se cargan desde la página de carga (casillas por fuente, botón Cargar) o con la CLI, y el botón «Borrar almacén de datos» lo vacía.

## Cargar datos desde la terminal

Con los servicios en marcha (`python -m app.lanzador`), porque la CLI lee los datos a través de los wrappers:

```powershell
cd backend
python -m app.cli reiniciar                                        # vacía el almacén y carga los 3 datasets
python -m app.cli cargar valenciana ..\data\pruebas\cv_errores.csv  # informe detallado de un fichero
```

La geocodificación abre un navegador (Chrome por defecto) con Selenium; no se llama a ninguna API, todas las peticiones las hace la propia página:

- **CartoCiudad** (https://www.cartociudad.es/visor/, del IGN/CNIG): escribe la dirección en el buscador del visor, pulsa el primer candidato del autocompletado que es del municipio buscado (si ninguno lo es, no da resultado) y lee de la pantalla el municipio del candidato y las coordenadas del globo del mapa. El CP, que el visor no muestra, se obtiene con la geocodificación inversa de gps-coordinates.net.
- **CP**: el de CartoCiudad para el portal siempre sustituye al del origen si no coincide. Si no se encuentra la calle (solo el municipio) no se obtiene CP. - **CP de la Comunitat Valenciana**: el origen trae coordenadas pero no CP, y el visor de CartoCiudad no tiene geocodificación inversa. Para eso se usa https://www.gps-coordinates.net/: se escriben la latitud y la longitud, se pulsa "Get Address" y se lee el CP de la dirección que muestra la página. Se descarta si es de otra provincia.

No hay caché: cada carga consulta la web, así que se ve trabajar al scraper. Requisitos: `pip install -r backend/requirements.txt` (incluye `selenium`) y tener Google Chrome instalado; Selenium Manager descarga solo el driver. Con `GEOCODIFICADOR_NAVEGADOR=edge` se usa Edge. La casilla «Ver el navegador» del formulario de carga muestra la ventana del navegador mientras trabaja (también `GEOCODIFICADOR_HEADLESS=false`).

Con `GEOCODIFICACION_ACTIVA=false` no se abre el navegador y las entidades quedan sin coordenadas ni CP obtenidos por la web.

## Ficheros de las entregas (Informe_XXX, Datos_XXX e informe-carga-XXX.pdf)

```powershell
cd backend
python -m app.cli entrega              # CV, CAN y CAT, cada una sobre una BD vacía
python -m app.cli entrega --zip M11-XX # además comprime los ficheros en entrega1/M11-XX.zip
python -m app.cli entrega --pdf M11-XX --salida ..\entrega2   # entrega final: informe-carga-M11-XX.pdf
python -m app.cli pdf ..\entrega2\informe.html ..\entrega2\informe-M11-XX.pdf   # la memoria en PDF
```

`--pdf` junta en un PDF, por cada fuente, los registros aceptados, reparados y rechazados y el estado de la base de datos tras su carga. Los PDF se imprimen con el mismo Chrome que usa el scraper. Para la demo, copia los ficheros que dé el profesor en `data/demo/` como `canarias.json`, `catalunya.xml` y `valenciana.csv`.

Para cada fuente vacía el almacén, carga su dataset de `data/demo/` y escribe en la carpeta de salida (`entrega1/` por defecto):
`Informe_XXX.txt` (registros correctos insertados, reparados con el error y la acción correctiva, rechazados con el error, repetidos y avisos) y `Datos_XXX.txt` / `Datos_XXX.xlsx` (tablas Provincia, Localidad y Entidad). Al terminar, el almacén solo tiene la última fuente: `python -m app.cli reiniciar` lo deja con las tres. El `.xlsx` necesita `openpyxl` (está en `requirements.txt`).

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
- [x] Coordenadas y CP por geocodificación (scraping en cada carga, con casilla para ver el navegador).
- [x] Tests con registros reales y erróneos (`backend/tests/`).
- [x] Entregable 2: formulario y API de carga y de búsqueda definitivos, mashup con el mapa.
- [x] Entrega final: memoria (`entrega2/informe.html`) e informe de carga en PDF (`python -m app.cli entrega --pdf`).

## Notas

- El almacén se crea automáticamente al arrancar (`data/warehouse/busquify.db`).
- La conversión UTM la hace el conversor de coordenadas (servicio HTTP) con `pyproj`.
- Se versionan los tres datasets de referencia; los ficheros subidos por la API de carga se guardan en `data/raw/{fuente}/` pero no se versionan.
