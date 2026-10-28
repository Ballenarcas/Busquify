# Busquify - Buscador de entidades

Base del proyecto de **Integración e Interoperabilidad (curso 2026-27)**. Implementa un integrador de entidades del Tercer Sector con apariencia de recurso único: un almacén de datos propio, procesos ETL para las tres administraciones, wrappers por fuente, API de carga/búsqueda y una interfaz web con mapa.

## Stack

- **Backend**: Python 3.11+, FastAPI, SQLAlchemy 2, SQLite.
- **ETL**: extractores JSON (Canarias), XML (Catalunya) y CSV (Comunitat Valenciana), mappings semánticos al esquema global Entidad/Localidad/Provincia, conversión UTM, validación/reparación e informe de incidencias.
- **Frontend**: HTML/CSS/JS sin build, mapa con OpenLayers.
- **Documentación**: Swagger/OpenAPI en `/docs` y documentos en `docs/`.

## Estructura

```
backend/
  app/
    api/            Endpoints de salud, búsqueda, carga y wrappers
    etl/            Extractores, mappings, transformación y pipeline
    wrappers/       Wrappers de consulta directa a cada fuente (stubs)
    geo/            Conversión de coordenadas UTM -> WGS84
    config.py       Configuración por variables de entorno
    db.py           Motor y sesión de SQLAlchemy
    models.py       Esquema del almacén de datos
    schemas.py      Contratos Pydantic de la API
    main.py         Aplicación FastAPI y servido del frontend
  tests/            Tests de API, transformación y pipeline
frontend/           Interfaz de búsqueda y de carga
data/
  raw/              Datasets originales por fuente
  warehouse/        Base de datos SQLite generada
docs/               Arquitectura, esquema global y API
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

## Tests

```powershell
python -m pytest
```

## Flujo de datos

1. Se sube un fichero por fuente desde el formulario de carga (`POST /api/load/{fuente}`).
2. El extractor correspondiente lee el fichero original.
3. El transformador aplica el mapping semántico, normaliza tipos y repara lo posible (CP, fechas, CIF, coordenadas).
4. Las entidades válidas se insertan o actualizan en el almacén (clave `fuente + source_id`).
5. Cada ejecución guarda un informe con totales e incidencias (`GET /api/load/runs`).
6. La búsqueda (`GET /api/search`) consulta el almacén y el frontend pinta los resultados en lista y mapa.

## Fuentes de datos

| Fuente | Formato | Extracto |
| --- | --- | --- |
| Canarias | JSON | Registro Regional de Entidades Colaboradoras en la prestación de servicios sociales |
| Catalunya | XML | `data/raw/catalunya/Entitats_ONGD_pretty.xml` |
| Comunitat Valenciana | CSV | `data/raw/valenciana/entidades_CV.csv` |
| Canarias | JSON | `data/raw/canarias/datos-abiertos-csv-segundo-trimestre26.json` |

Los mappings están en `backend/app/etl/mappings.py`; su correspondencia con el diagrama y las hojas de mapping está documentada en `docs/esquema-global.md`.

## Estado y siguientes pasos

- [x] Estructura base, almacén y API.
- [x] Pipeline ETL con validación, reparación e informe.
- [x] Frontend de búsqueda con mapa y formulario de carga.
- [ ] Ajustar extractores y mappings a los datasets definitivos.
- [ ] Implementar los wrappers reales (hoy son stubs que devuelven 501).
- [ ] Añadir geocodificación de direcciones sin coordenadas.
- [ ] Completar la documentación de cada API y los diagramas de mappings.
- [ ] Autenticación y control de acceso al formulario de carga (si el alcance lo requiere).

## Notas

- El almacén se crea automáticamente al arrancar (`data/warehouse/busquify.db`).
- La conversión UTM usa `pyproj` o, si se configura `COORDINATES_SERVICE_URL`, un servicio HTTP externo.
- Los datasets originales no se versionan: se guardan en `data/raw/{fuente}/` al subirlos.
