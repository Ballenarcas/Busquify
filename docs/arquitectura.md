# Arquitectura

Busquify implementa la arquitectura del enunciado (diapositiva «Arquitectura»): **tres wrappers REST**,
uno por fuente, con su «API de búsqueda»; un **conversor de coordenadas** al que se llama por HTTP;
en el back-end, los **extractores**, el **almacén** y las **API de búsqueda y de carga**; y en el
front-end, el **formulario de acceso** (búsqueda + mapa) y el **formulario de carga**.

Dentro del back-end el código sigue **clean architecture**: dominio, aplicación, infraestructura e
interfaces, y las dependencias solo apuntan hacia dentro.

## 1. Servicios (diagrama del enunciado)

```mermaid
flowchart TB
    subgraph Front["Front-end"]
        FA["Formulario de acceso<br/>index.html (búsqueda + mapa)"]
        FC["Formulario de carga<br/>load.html"]
    end

    subgraph Back["Back-end · app.main :8000"]
        AB["API de búsqueda<br/>GET /api/search · /api/search/geojson"]
        AC["API de carga<br/>POST /api/load · DELETE /api/load"]
        ALM[("Almacén de datos<br/>SQLite")]
        ECAN[Extractor CAN]
        ECAT[Extractor CAT]
        ECV[Extractor CV]
    end

    FA -- JSON --> AB
    FC -- JSON --> AC
    AB <--> ALM
    AC --> ECAN & ECAT & ECV
    ECAN & ECAT & ECV --> ALM

    WCAN["Wrapper_CAN :8101<br/>API de búsqueda<br/>JSON"]
    WCAT["Wrapper_CAT :8102<br/>API de búsqueda<br/>XML → JSON"]
    WCV["Wrapper_CV :8103<br/>API de búsqueda<br/>CSV → JSON"]
    CONV["Conversor de coordenadas :8100<br/>Selenium (CartoCiudad) · pyproj"]

    ECAN <-- "JSON CAN (HTTP)" --> WCAN
    ECAT <-- "JSON CAT (HTTP)" --> WCAT
    ECV <-- "JSON CV (HTTP)" --> WCV
    WCAN -- http --> CONV
    WCAT -- http --> CONV
    ECV -. "UTM → WGS84 y CP (http)" .-> CONV
```

| Servicio | Proceso | Qué hace |
| --- | --- | --- |
| **Wrapper_CAN** | `app.servicios.wrappers.canarias:app` (:8101) | Lee el JSON de Canarias y lo sirve paginado en `GET /registros`. Como la fuente no trae coordenadas, pide al conversor las de cada registro y las añade en `_coordenadas`. |
| **Wrapper_CAT** | `app.servicios.wrappers.catalunya:app` (:8102) | Lee el XML de Catalunya y lo sirve como JSON. También pide las coordenadas al conversor. |
| **Wrapper_CV** | `app.servicios.wrappers.valenciana:app` (:8103) | Lee el CSV de la Comunitat Valenciana y lo sirve como JSON. La fuente ya trae coordenadas (UTM). |
| **Conversor de coordenadas** | `app.servicios.conversor:app` (:8100) | `GET /coordenadas`: dirección → coordenadas y CP, con **Selenium** sobre el visor de CartoCiudad (material de apoyo de la asignatura), validación y caché. `GET /utm`: UTM ETRS89 → WGS84 con pyproj. `GET /codigo-postal`: coordenadas → CP (Selenium sobre gps-coordinates.net, porque el visor no tiene búsqueda inversa). `GET /buscar`: texto libre → coordenadas. |
| **API de búsqueda y de carga** | `app.main:app` (:8000) | API REST para los dos formularios, y la web (`frontend/`). |

Los wrappers son **transformación sintáctica**: devuelven los mismos campos y valores que el origen
(un `_U` sigue siendo `_U`). Los extractores son **transformación semántica**: aplican el mapping
(hojas de `docs/mappings/`), validan, reparan e informan. Cada servicio publica su OpenAPI en `/docs`.

Para pedir las coordenadas, los wrappers de CAN y CAT envían al conversor la calle, el municipio, el
CP y la provincia **ya interpretados con el mapping de su fuente** (`Extractor.datos_geocodificacion`).
Así el conversor recibe direcciones limpias: por ejemplo, el municipio de Catalunya restaurado con la
tabla del INE en lugar de `SantaColomadeGramenet`.

Arranque de todo: `python -m app.lanzador` (desde `backend/`).

## 2. Capas (clean architecture)

```mermaid
flowchart LR
    subgraph Interfaces["interfaces · entrada"]
        API["api/ (FastAPI)"]
        CLI["cli.py"]
    end
    subgraph Infra["infraestructura · salida"]
        SQL["persistencia/ (SQLAlchemy)"]
        HTTP["http.py (wrappers, conversor)"]
        IA["clasificador_ambito.py (Gemini/Claude)"]
    end
    subgraph App["aplicacion"]
        UC["cargar.py (casos de uso)"]
        EXT["extractores/"]
        PORT["puertos.py"]
    end
    subgraph Dom["dominio"]
        NOR["normalizacion.py"]
        INF["informe.py"]
    end
    API --> UC
    CLI --> UC
    UC --> EXT --> NOR
    UC --> PORT
    EXT --> PORT
    SQL -. implementa .-> PORT
    HTTP -. implementa .-> PORT
    IA -. implementa .-> PORT
    COMP["composicion.py"] --> UC & SQL & HTTP & IA
```

| Capa | Carpeta | Contenido | Puede depender de |
| --- | --- | --- | --- |
| **Dominio** | `backend/app/dominio/` | Reglas del negocio sin tecnología: incidencias e informe (`informe.py`), normalización y validación de texto, CP, teléfonos, emails, URL, tablas INE de provincias y municipios, los 12 ámbitos (`normalizacion.py`). | Nada (solo la biblioteca estándar). |
| **Aplicación** | `backend/app/aplicacion/` | **Puertos** (`puertos.py`): `FuenteDeRegistros`, `ConversorCoordenadas`, `ClasificadorAmbito`, `Almacen`. **Extractores** con el mapping de cada fuente (`extractores/`). **Casos de uso** (`cargar.py`): cargar una fuente, borrar el almacén, buscar, historial. | Dominio. |
| **Infraestructura** | `backend/app/infraestructura/` | Implementaciones de los puertos: almacén SQLAlchemy con el modelo de tablas (`persistencia/`), clientes HTTP de los wrappers y del conversor (`http.py`), clasificador de ámbito con IA (`clasificador_ambito.py`). | Aplicación y dominio. |
| **Interfaces** | `backend/app/interfaces/api/`, `backend/app/cli.py` | Adaptadores de entrada: routers REST (búsqueda, carga, geocodificación, salud) y CLI. Traducen HTTP o argumentos a casos de uso; no tienen SQL ni reglas. | Aplicación (y la composición). |
| **Composición** | `backend/app/composicion.py`, `main.py` | El único sitio que elige las implementaciones de cada puerto y monta los casos de uso. | Todo. |
| **Servicios** | `backend/app/servicios/` | Los procesos aparte del diagrama: `wrappers/` y `conversor/` (Selenium, pyproj, caché). | Dominio, aplicación e infraestructura. |

La regla de dependencias **se comprueba en los tests** (`tests/test_arquitectura.py`): el dominio no
importa nada de fuera ni ningún framework, y la aplicación no importa infraestructura, interfaces,
FastAPI, SQLAlchemy, httpx ni Selenium.

Gracias a los puertos, los extractores y los casos de uso se prueban sin red. En los tests, los
wrappers y el conversor se sirven en el propio proceso (`conftest.py`), pero la carga sigue pasando
por HTTP: wrapper → extractor y wrapper → conversor.

## 3. Flujo de una carga

1. El **formulario de carga** envía `POST /api/load {"fuentes": [...]}` (o la CLI `python -m app.cli cargar`).
2. El caso de uso `cargar_fuente` (`aplicacion/cargar.py`) abre la carga en el almacén y pide los
   registros al **wrapper** de la fuente (puerto `FuenteDeRegistros` → `WrappersHTTP`).
3. El wrapper lee el fichero (JSON, XML o CSV) y lo devuelve en JSON paginado. Los de CAN y CAT
   añaden `_coordenadas`, que piden al **conversor**.
4. El **extractor** de la fuente detecta duplicados (`preparar`) y transforma cada registro al esquema
   global (`extraer`), informando de cada error, reparación o aviso. Para la CV pide al conversor el
   paso de UTM a WGS84 y el CP (puerto `ConversorCoordenadas`). El ámbito de Catalunya lo elige la IA
   (puerto `ClasificadorAmbito`).
5. El **almacén** (`AlmacenSQL`) guarda cada entidad con *upsert* por `(fuente, source_id)`, crea o
   reutiliza su localidad y su provincia, y al final registra el informe en `cargas`.

## 4. Severidad de las incidencias

| Severidad | Significado | Efecto en el informe |
| --- | --- | --- |
| `error` | El registro no se puede usar (sin nombre, sin identificador, de otra comunidad). | Se descarta y cuenta como erróneo. |
| `reparado` | Un valor estaba mal y se ha corregido. | Se guarda y cuenta como correcto y como reparado. |
| `aviso` | Falta información o hay algo sospechoso, pero el registro es usable. | Se guarda y cuenta como correcto. |

El informe siempre cumple `total = correctos + erróneos + duplicados`.

## 5. Decisiones

- **Servicios separados, como en el diagrama.** Cada wrapper y el conversor son procesos con su API
  REST, así que una fuente puede cambiar de formato o de ubicación sin tocar el back-end.
- **El conversor lo llaman los wrappers de las fuentes sin coordenadas** (CAN y CAT), como dibuja el
  diagrama. La CV ya trae coordenadas: su extractor solo pide al conversor el paso a WGS84 y el CP.
- **Selenium para geocodificar** (visor de CartoCiudad; gps-coordinates.net solo para el CP inverso), la técnica del seminario de la asignatura.
  Para no depender de la web en cada recarga, cada respuesta se guarda en `data/cache/geocode_web.json`.
- **Puertos e inyección de dependencias** en lugar de importar la infraestructura desde los
  extractores. Así se prueban con implementaciones falsas y la tecnología se puede cambiar sin tocar
  el mapping.
- **Un extractor por fuente**, porque cada hoja de mapping corresponde a un fichero de código.
- **Tablas de referencia oficiales.** P.nombre sale siempre de la tabla de provincias del INE, para
  que sea igual en todas las fuentes, y los municipios se restauran con la relación del INE.
- **Una carga nunca aborta por un registro.** Descarta lo irrecuperable, repara lo posible y deja
  traza de todo.
- **SQLite** como almacén: no necesita servidor, y SQLAlchemy permite pasar a PostgreSQL cambiando
  `DATABASE_URL`.
