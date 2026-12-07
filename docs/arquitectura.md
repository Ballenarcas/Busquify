# Arquitectura

Busquify implementa la arquitectura del enunciado (diapositiva «Arquitectura») con las **5 API**
que pide (diapositiva «API en el proyecto»), cada una en su propio proceso y puerto, como si
estuvieran en servidores distintos: **API de búsqueda**, **API de carga** y un **wrapper REST por
fuente**. Además hay un **conversor de coordenadas** al que los extractores llaman por HTTP, y en el
front-end, el **formulario de acceso** (búsqueda + mapa, el mashup) y el **formulario de carga**.

Dentro del back-end el código sigue **clean architecture**: dominio, aplicación, infraestructura e
interfaces, y las dependencias solo apuntan hacia dentro.

## 1. Servicios (diagrama del enunciado)

```mermaid
flowchart TB
    subgraph Front["Front-end · app.web :8000 (estática)"]
        FA["Formulario de acceso<br/>index.html (búsqueda + mapa)"]
        FC["Formulario de carga<br/>load.html"]
    end

    subgraph Back["Back-end"]
        AB["API de búsqueda :8001<br/>GET /api/search · /api/search/geojson"]
        AC["API de carga :8002<br/>POST /api/load · DELETE /api/load"]
        ALM[("Almacén de datos<br/>SQLite")]
        ECAN[Extractor CAN]
        ECAT[Extractor CAT]
        ECV[Extractor CV]
    end

    FA -- JSON --> AB
    FC -- JSON --> AC
    AB --> ALM
    AC --> ECAN & ECAT & ECV
    ECAN & ECAT & ECV --> ALM

    WCAN["Wrapper_CAN :8101<br/>JSON"]
    WCAT["Wrapper_CAT :8102<br/>XML → JSON"]
    WCV["Wrapper_CV :8103<br/>CSV → JSON"]
    CONV["Conversor de coordenadas :8100<br/>Selenium (CartoCiudad) · pyproj"]

    ECAN <-- "JSON CAN (HTTP)" --> WCAN
    ECAT <-- "JSON CAT (HTTP)" --> WCAT
    ECV <-- "JSON CV (HTTP)" --> WCV
    ECAN & ECAT & ECV <-- http --> CONV
```

| Servicio | Proceso | Qué hace |
| --- | --- | --- |
| **Web** | `app.web:app` (:8000) | Sirve la web estática (`frontend/`). No tiene lógica: el navegador llama a la API de búsqueda y a la de carga. |
| **API de búsqueda** | `app.api_busqueda:app` (:8001) | `GET /api/search` y `GET /api/search/geojson`. Solo lee el almacén. Es la única API que usa el mashup del mapa. |
| **API de carga** | `app.api_carga:app` (:8002) | `POST /api/load` (fuentes seleccionadas), `DELETE /api/load` (borrar el almacén), `POST /api/load/{fuente}` (fichero subido) y `GET /api/load/runs`. Contiene los extractores. |
| **Wrapper_CAN** | `app.servicios.wrappers.canarias:app` (:8101) | Lee el JSON de Canarias y lo sirve paginado en `GET /registros`; `POST /registros` traduce un fichero que se le envía. |
| **Wrapper_CAT** | `app.servicios.wrappers.catalunya:app` (:8102) | Lo mismo con el XML de Catalunya. |
| **Wrapper_CV** | `app.servicios.wrappers.valenciana:app` (:8103) | Lo mismo con el CSV de la Comunitat Valenciana. |
| **Conversor de coordenadas** | `app.servicios.conversor:app` (:8100) | `GET /coordenadas`: dirección → coordenadas y CP, con **Selenium** sobre el visor de CartoCiudad (material de apoyo de la asignatura), validación y caché. `GET /utm`: UTM ETRS89 → WGS84 con pyproj. `GET /codigo-postal`: coordenadas → CP (Selenium sobre gps-coordinates.net, porque el visor no tiene búsqueda inversa). `GET /buscar`: texto libre → coordenadas. |

La API de búsqueda y la de carga comparten el almacén (SQLite en modo WAL, para que una carga no
bloquee las búsquedas), pero son servicios independientes: se puede parar una sin afectar a la otra.

Los wrappers son **transformación sintáctica**: devuelven los mismos campos y valores que el origen
(un `_U` sigue siendo `_U`). Los extractores son **transformación semántica**: aplican el mapping
(hojas de `docs/mappings/`), validan, reparan e informan. Cada servicio publica su OpenAPI en `/docs`.

Para pedir las coordenadas, los extractores de CAN y CAT envían al conversor la calle, el municipio, el
CP y la provincia **ya interpretados con el mapping de su fuente** (`Extractor.datos_geocodificacion`).
Así el conversor recibe direcciones limpias: por ejemplo, el municipio de Catalunya restaurado con la
tabla del INE en lugar de `SantaColomadeGramenet`.

Arranque de todo: `python -m app.lanzador` (desde `backend/`). Con `HOST=0.0.0.0` los servicios quedan
abiertos a la red, para el despliegue en la máquina virtual.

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
| **Interfaces** | `backend/app/interfaces/api/`, `backend/app/cli.py` | Adaptadores de entrada: routers REST (búsqueda, carga, salud) y CLI. Traducen HTTP o argumentos a casos de uso; no tienen SQL ni reglas. | Aplicación (y la composición). |
| **Composición** | `backend/app/composicion.py`, `api_busqueda.py`, `api_carga.py` | El único sitio que elige las implementaciones de cada puerto y monta los casos de uso. | Todo. |
| **Servicios** | `backend/app/servicios/` | Los procesos aparte del diagrama: `wrappers/` y `conversor/` (Selenium, pyproj, caché). | Dominio, aplicación e infraestructura. |

La regla de dependencias **se comprueba en los tests** (`tests/test_arquitectura.py`): el dominio no
importa nada de fuera ni ningún framework, y la aplicación no importa infraestructura, interfaces,
FastAPI, SQLAlchemy, httpx ni Selenium.

Gracias a los puertos, los extractores y los casos de uso se prueban sin red. En los tests, los
wrappers y el conversor se sirven en el propio proceso (`conftest.py`), pero la carga sigue pasando
por HTTP: wrapper → extractor y extractor → conversor.

## 3. Flujo de una carga

1. El **formulario de carga** envía `POST /api/load {"fuentes": [...]}` (o la CLI `python -m app.cli cargar`).
2. El caso de uso `cargar_fuente` (`aplicacion/cargar.py`) abre la carga en el almacén y pide los
   registros al **wrapper** de la fuente (puerto `FuenteDeRegistros` → `WrappersHTTP`).
3. El wrapper lee su dataset (JSON, XML o CSV) y lo devuelve en JSON paginado. Si se ha subido un
   fichero, la API de carga se lo **envía** (`POST /registros`): el wrapper no comparte disco con ella.
4. El **extractor** de la fuente detecta duplicados (`preparar`) y transforma cada registro al esquema
   global (`extraer`), informando de cada error, reparación o aviso. Pide al **conversor** (puerto
   `ConversorCoordenadas`) las coordenadas de CAN y CAT, y el paso de UTM a WGS84 y el CP de la CV. El ámbito de Catalunya lo elige la IA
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

- **Cinco API separadas, como pide el enunciado.** Búsqueda, carga y cada wrapper son procesos con
  su API REST y su puerto. Se comunican solo por HTTP (los wrappers ni siquiera comparten disco con la
  API de carga), así que cada uno podría estar en otro servidor cambiando su URL en `.env`.
- **El conversor lo llaman los extractores**, como dibuja el diagrama (flecha http al back-end). Los
  wrappers solo cambian el formato; geocodificar es parte de la transformación semántica.
- **El mashup es cliente de la API de búsqueda** y de nada más: pinta lo que ella devuelve. Las
  coordenadas se obtienen en la carga, así que el mapa no geocodifica ni escribe en el almacén.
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
