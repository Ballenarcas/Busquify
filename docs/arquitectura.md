# Arquitectura de Busquify (Entrega 1)

Busquify integra en un almacén propio las entidades del Tercer Sector que
publican tres administraciones, cada una en un formato distinto:

| Fuente | Formato original | Fichero de ejemplo (`data/raw/`) |
| --- | --- | --- |
| Canarias | JSON | `canarias/datos-abiertos-csv-segundo-trimestre26.json` |
| Catalunya | XML (registro ONGD; también admite la exportación Socrata) | `catalunya/Entitats_ONGD_pretty.xml` |
| Comunitat Valenciana | CSV | `valenciana/entidades_CV.csv` |

La Entrega 1 cubre **wrappers, extractores, mappings, validación y almacén**.
La API de carga/consulta, los formularios y el mapa son de la Entrega 2.

## 1. Flujo

```mermaid
flowchart LR
    subgraph Fuentes
        F1[(JSON Canarias)]
        F2[(XML Catalunya)]
        F3[(CSV C. Valenciana)]
    end

    subgraph Wrappers["Wrappers REST (FastAPI)"]
        W1["Wrapper_CAN :8101<br/>GET /registros"]
        W2["Wrapper_CAT :8102<br/>XML → JSON"]
        W3["Wrapper_CV :8103<br/>CSV → JSON"]
    end

    F1 --> W1
    F2 --> W2
    F3 --> W3

    subgraph ETL["ETL (python -m app.cli)"]
        E[Extractor HTTP<br/>pagina el wrapper]
        T[Transformación<br/>mappings + validación + reparación]
        D{Duplicados<br/>en la carga}
        L[Loader<br/>upsert por fuente + source_id]
    end

    W1 -- JSON --> E
    W2 -- JSON --> E
    W3 -- JSON --> E
    E --> T --> D --> L --> A[(Almacén SQLite<br/>entidades · localidades ·<br/>provincias · cargas)]

    C["Conversor de coordenadas :8100<br/>GET /utm · GET /geocodificar"]
    T -- "UTM → WGS84 (HTTP)" --> C
    T -. "dirección → lat/lon<br/>(--geocodificar)" .-> C
    C -. Selenium .-> G[[coordenadas-gps.com]]
    C --- K[(geocache.json)]

    T -- incidencias --> R[Informe:<br/>errores · reparados · avisos]
    D -- duplicados --> R
    R --> A
```

Cada caja azul es un **proceso independiente** que se comunica por HTTP. El ETL
no lee ficheros ni convierte coordenadas por sí mismo: pide los registros a su
wrapper y las coordenadas al conversor. `python -m app.servicios` levanta los
cuatro servicios; cada uno publica su documentación OpenAPI en `/docs`.

## 2. Módulos

| Módulo | Fichero | Qué hace |
| --- | --- | --- |
| Lectores de formato | `backend/app/etl/extractors/formats.py` | Lee JSON (lista, envoltorio, JSON Lines), XML (namespaces, Socrata `<row><row>`) y CSV (BOM, UTF-8/cp1252, `, ; \| tab`). Lo usan los wrappers. |
| Wrappers REST | `backend/app/wrappers/__init__.py` (+ `canarias.py`, `catalunya.py`, `valenciana.py`) | Un servicio FastAPI por fuente. `GET /registros?fichero=&offset=&limit=` devuelve `{fuente, fichero, total, offset, limit, registros}`. Sin `fichero` sirve el dataset de `data/raw/{fuente}`; solo sirve ficheros dentro de `data/raw` y `demo/`. Cachea la lectura por fecha de modificación. |
| Extractores | `backend/app/etl/extractors/base.py` (+ uno por fuente) | Cliente HTTP del wrapper: recorre las páginas y entrega filas JSON. Si el wrapper no responde, la carga falla con un mensaje que indica cómo arrancarlo. |
| Mappings | `backend/app/etl/mappings.py` | Alias de cada atributo del esquema global por fuente (los específicos tienen prioridad sobre los genéricos), alias de ámbito, enumeración de 12 ámbitos y tabla de provincias INE. `campo_propio()` dice si una fuente publica un atributo. |
| Normalización de claves | `backend/app/etl/keys.py` | `Código Postal`, `codi_postal`, `C.P.` → `codigo_postal`. |
| Detección de fuente | `backend/app/etl/detect.py` | Para `--fichero` sin `--fuente`: puntúa la cabecera contra los alias; si empata pide `--fuente`. |
| Transformación | `backend/app/etl/transform.py` | Fila → registro del esquema global: `source_id`, nombre, dirección, CP, provincia, localidad, ámbito, coordenadas, contacto, URL. Cada comprobación genera incidencias (§5). |
| Pipeline | `backend/app/etl/pipeline.py` | Orquesta extractor → transformación → duplicados → geocodificación opcional → loader. Cuenta totales, guarda el informe en `cargas` y emite los avisos que son de la fuente, no del registro. |
| Loader | `backend/app/etl/loader.py` | Mantiene los catálogos `provincias` y `localidades` y hace *upsert* de `entidades` por `(fuente, source_id)`. |
| Informe | `backend/app/etl/report.py` | `Incidencia(mensaje, severidad, source_id, campo)` y `PipelineReport`. |
| Conversor de coordenadas | `backend/app/conversor/__init__.py`, `geocodificador.py` | Servicio FastAPI: `/utm` (pyproj, EPSG:258xx → WGS84) y `/geocodificar` (Selenium sobre coordenadas-gps.com, caché JSON, pausa entre búsquedas). |
| Cliente del conversor | `backend/app/geo/coordinates.py` | `utm_to_wgs84()` y `geocodificar()` por HTTP con un cliente reutilizado. |
| Modelo | `backend/app/models.py`, `backend/app/db.py` | Tablas SQLAlchemy y motor. Solo `create_all`; `--reiniciar` recrea el almacén. |
| CLI | `backend/app/cli.py` | `--todas`, `--fichero`, `--fuente`, `--reiniciar`, `--geocodificar [N]`, `--resumen`, `--muestra N`. |
| Arranque de servicios | `backend/app/servicios.py` | Lanza los tres wrappers y el conversor con uvicorn. |

## 3. Modelo de datos

```mermaid
erDiagram
    PROVINCIA ||--|{ LOCALIDAD : en_provincia
    LOCALIDAD ||--o{ ENTIDAD : en_localidad
    PROVINCIA {
        string codigo PK "INE, 2 dígitos"
        string nombre
    }
    LOCALIDAD {
        string codigo PK "INE municipal o provincia-nombre"
        string nombre
        string provincia_codigo FK
    }
    ENTIDAD {
        int id PK
        string fuente "extra: canarias | catalunya | valenciana"
        string source_id "extra: id en la fuente"
        string cod_entidad
        string nombre
        enum ambito "12 valores, CHECK"
        string direccion
        string codigo_postal
        float longitud
        float latitud
        text descripcion
        string contacto
        string url
        string localidad_codigo FK
        text datos_origen "extra: fila original en JSON"
    }
    CARGA {
        int id PK
        string fuente
        string fichero
        string estado
        int total
        int correctos
        int reparados
        int erroneos
        text incidencias "JSON"
    }
```

### Correspondencia con el UML del enunciado

| UML | Almacén | Comentario |
| --- | --- | --- |
| `Entidad(cod_entidad, nombre, ambito, direccion, codigo_postal, longitud, latitud, descripcion, contacto, URL)` | `entidades` con las mismas columnas (`URL` → `url`) | `ambito` es un `Enum` de SQLAlchemy con `CHECK` (los 12 valores; un valor fuera de la lista no se puede insertar). |
| `en_localidad` (`* → 1`) | `entidades.localidad_codigo` → `localidades.codigo` | Admite nulo: si no se puede determinar la provincia, no se puede crear la localidad (ver §6). |
| `Localidad(codigo, nombre)` | `localidades` | |
| `en_provincia` (`1..* → 1`) | `localidades.provincia_codigo` → `provincias.codigo`, `NOT NULL` | La provincia de una entidad se obtiene **siempre a través de su localidad**: `Entidad` no tiene columnas de provincia. |
| `Provincia(codigo, nombre)` | `provincias` | Código INE de 2 dígitos y nombre canónico de la tabla de `mappings.py`. |

### Columnas extra y por qué

- **`fuente` + `source_id`** (clave única): identifican la fila en su origen. Permiten
  recargar un dataset actualizando en lugar de duplicar (*upsert*) y detectar
  duplicados dentro de una carga. `cod_entidad` no sirve para esto porque
  Catalunya no lo publica (se rellena con el id interno) y no es único entre fuentes.
- **`datos_origen`**: la fila original en JSON. Trazabilidad: ante una incidencia se
  puede ver qué venía exactamente en la fuente sin volver a descargarla.
- **`id`**: clave subrogada para la futura API.
- **`creado_en`, `actualizado_en`**: auditoría de cargas sucesivas.
- **`cargas`**: historial de ejecuciones con el informe completo de incidencias
  (el enunciado pide informar de registros erróneos y reparados).

## 4. Mappings por fuente

La tabla completa de correspondencias está en [`esquema-global.md`](esquema-global.md);
las definiciones ejecutables, en `backend/app/etl/mappings.py`.

## 5. Catálogo de incidencias

Severidades:

- **`error`**: el registro **se descarta** (no se carga) y cuenta en «descartados».
- **`reparado`**: el registro se carga con el dato corregido; cuenta en «con reparaciones».
- **`aviso`**: el registro se carga; el dato dudoso se anula o se conserva según el caso.

| Tipo de error (enunciado) | Qué comprueba el código | Dónde | Severidad | ¿Se repara? |
| --- | --- | --- | --- | --- |
| Nulos | Registro sin nombre | `transform.build_entidad` | error | No: se descarta |
| Nulos | Ámbito vacío en una fuente que lo publica | `transform._ambito` | reparado | Sí: `VOLUNTARIADO_Y_PARTICIPACION_COMUNITARIA`, con el valor original en el mensaje |
| Nulos | Fuente que no publica CP (Canarias, C. Valenciana) | `pipeline.run_pipeline` | aviso | No; **un aviso por carga** con el número de entidades afectadas |
| Nulos | Fuente que no publica ámbito (Catalunya) | `pipeline.run_pipeline` | aviso | Se asigna el ámbito por defecto; un aviso por carga |
| Nulos | CP vacío en una fuente que sí lo publica | `transform._codigo_postal` | aviso | No |
| Nulos | Provincia vacía (`_U`) o inexistente (`99`) | `transform._provincia` | reparado | Sí: se deriva del CP reparado o del código INE municipal |
| Nulos | Sin coordenadas (Canarias, Catalunya) | `transform.geocodificar_entidad` (con `--geocodificar`) | reparado / aviso | Sí si el geocodificador la encuentra; si falla, coordenadas nulas con aviso |
| Formato | CP con menos de 5 dígitos o con símbolos (`8006`, `3500-4`, `35004.`) | `transform._codigo_postal` | reparado | Sí: `08006`, `35004` |
| Formato | CP no numérico | `transform._codigo_postal` | aviso | No: se anula |
| Formato | Teléfono que no son 9 dígitos españoles (admite `+34` y `(34)`) | `transform._contacto` | aviso | No: no se guarda en `contacto` |
| Formato | Email sin formato `usuario@dominio.tld` | `transform._contacto` | aviso | No: no se guarda en `contacto` |
| Formato | URL sin esquema | `transform.build_entidad` | — | Sí, en silencio: se antepone `https://` |
| Formato | Coordenadas en UTM | `transform._coordenadas` + conversor `/utm` | reparado | Sí: WGS84 |
| Formato | Ámbito no reconocido | `transform._ambito` | reparado | Sí: `INCLUSION_SOCIAL`, con el valor original en el mensaje |
| Fuera de rango | CP cuya provincia no existe (`99033`) | `transform._codigo_postal` | aviso | No: se anula |
| Fuera de rango | Coordenadas fuera de la comunidad de la fuente (caja aproximada) | `transform._ubicar` | error | No: se descarta |
| Fuera de rango | Latitud/longitud (o x/y UTM) intercambiadas | `transform._ubicar` | reparado | Sí: se intercambian si así caen dentro de la comunidad |
| Fuera de rango | Geocodificación que cae fuera de la comunidad | `transform._geocodificar` | aviso | No: coordenadas nulas |
| Duplicados | Mismo `source_id` dos veces en una carga | `pipeline.run_pipeline` | error | Se conserva la primera aparición y se descartan las siguientes |
| Duplicados | Mismo nombre y dirección normalizados con distinto `source_id` | `pipeline.run_pipeline` | aviso | No: se cargan ambos (duplicado *probable*) |
| Semánticos | El CP no corresponde a la provincia del origen | `transform._provincia` | aviso | No: no se sabe cuál de los dos es correcto; se usa la provincia del origen |
| Semánticos | El código INE del municipio no corresponde a la provincia del origen | `transform._provincia` | aviso | Igual que el anterior |
| Servicio | Conversor de coordenadas caído | `transform._coordenadas` | aviso | Coordenadas nulas; la carga continúa |
| Servicio | Wrapper caído o fichero no permitido | `extractors/base.py` | error de carga | La carga queda `fallida` con el motivo |

Resultado con los datasets reales (`--todas --reiniciar`):

| Fuente | Registros | Cargadas | Descartadas | Motivo principal |
| --- | --- | --- | --- | --- |
| Canarias | 810 | 749 | 61 | Duplicados por `numero_registro` (misma entidad listada en varias áreas) |
| Catalunya | 765 | 765 | 0 | 667 avisos de email/teléfono (el export quita los puntos: `gmailcom`) |
| C. Valenciana | 1697 | 1664 | 33 | Duplicados por `ni_centro` (un centro con varios tipos/sectores) |

Almacén final: 3178 entidades, 528 localidades, 18 provincias.

## 6. Decisiones de diseño

| Decisión | Por qué | Alternativa descartada |
| --- | --- | --- |
| Wrappers y conversor como **procesos FastAPI** independientes | Es la arquitectura del enunciado; cada fuente se puede sustituir o escalar sin tocar el ETL, y FastAPI da OpenAPI gratis. | Wrappers como funciones dentro del ETL (era lo que había): no cumple "servicio aparte". |
| Los wrappers **reutilizan `formats.py`** y detectan el formato del fichero | Mantiene la robustez ya probada (BOM, delimitadores, namespaces) y permite servir las variantes de `demo/`. | Un lector rígido por wrapper (solo XML en CAT…): rompería la demo de cabeceras alternativas. |
| Wrappers con parámetro `fichero` limitado a `data/raw` y `demo/` | El CLI puede cargar ficheros concretos sin exponer el disco entero. | Subida de ficheros por POST: es la API de carga de la Entrega 2. |
| Paginación `offset/limit` | Simple, y el extractor no necesita conocer el tamaño. | Devolver todo de una vez: no escala con datasets grandes. |
| `source_id`: id de la fuente; en C. Valenciana `ni_centro`; último recurso, hash de nombre+dirección+localidad | El número de fila (y la columna `id` de la CV, que es un correlativo de la exportación) cambia al reordenar el fichero y provocaba upserts sobre la entidad equivocada. | `"{fuente}-{fila}"`: inestable. |
| Duplicados exactos: **se conserva el primero** | El esquema global admite un solo ámbito por entidad, así que no hay dónde fusionar las áreas distintas que traen las repeticiones. | Fusionar: exigiría una relación entidad–ámbito N:M, fuera del UML. |
| Localidad con clave **INE** o **`{provincia}-{nombre normalizado}`** | Un municipio = una localidad. Catalunya no publica código de municipio y usar el CP partía Barcelona en decenas de localidades. | CP como código de localidad (descartado por eso); tabla INE completa de municipios (dependencia extra para la Entrega 1). |
| Provincia: la del origen si existe en la tabla INE; si no, derivada del **CP ya reparado** o del INE municipal | Corrige el error de derivar con el CP sin reparar (`8001` → provincia `80`). | — |
| `localidad_codigo` admite nulo | Sin provincia no se puede crear la localidad (la FK de `en_provincia` es obligatoria) y preferimos cargar la entidad con aviso a perderla. | Descartar la entidad. |
| `ambito` con `Enum` + `CHECK` | La restricción vive en la base de datos, no solo en el código. | `String` libre (lo que había). |
| Coordenadas: **caja aproximada por comunidad** | Detecta valores imposibles (`9999999`) e intercambiados con una comparación. | Polígonos reales de las comunidades: más precisión de la necesaria y dependencia GIS. |
| Geocodificación **opcional** (`--geocodificar [N]`) con caché | La primera vez son ~1.500 búsquedas con pausa (más de una hora); con la caché, las siguientes son instantáneas. | Siempre activa: la demo sería inviable. |
| Selenium ejecuta `codeAddress()` por JavaScript | La página muestra un banner de consentimiento que tapa el formulario; así no se acepta nada y se evita el mapa, que no carga sin WebGL (se sustituye por objetos vacíos). | Pulsar el botón: obliga a aceptar el banner. |
| SQLite | Sin servidor; cambiar a PostgreSQL es cambiar `DATABASE_URL`. | — |
| Sin migraciones | La Entrega 1 parte de un almacén vacío; `--reiniciar` lo recrea. | Migración de esquemas antiguos (eliminada). |

## 7. Cómo ejecutar la demo

Desde la raíz del repo, con el entorno virtual activado:

```powershell
pip install -r backend\requirements.txt
cd backend
```

1. **Arrancar los servicios** (en una terminal aparte; se quedan en marcha):

   ```powershell
   python -m app.servicios
   ```

   Abrir `http://127.0.0.1:8102/docs` para enseñar la API OpenAPI del Wrapper_CAT
   y probar `GET /registros?limit=2`: el XML de Catalunya sale como JSON.

2. **Carga completa** desde los wrappers:

   ```powershell
   python -m app.cli --todas --reiniciar --muestra 3
   ```

3. **Errores e incidencias** con las muestras de `demo/errores/`:

   ```powershell
   python -m app.cli --fichero ..\demo\errores\canarias_errores.json
   python -m app.cli --fichero ..\demo\errores\catalunya_errores.xml
   python -m app.cli --fichero ..\demo\errores\valenciana_errores.csv
   ```

4. **Geocodificación** (necesita Edge, Chrome o Firefox; `GEOCODER_NAVEGADOR`):

   ```powershell
   python -m app.cli --fichero ..\demo\errores\canarias_errores.json --geocodificar 3 --muestra 3
   ```

5. **Tests**: `cd ..` y `python -m pytest`.

El guion detallado, con qué señalar en cada paso, está en [`demo.md`](demo.md).

## 8. Puntos abiertos

- Entidades de los registros autonómicos con sede en otra comunidad (Canarias
  publica entidades de Madrid, Murcia…): si traen coordenadas, la regla de la caja
  por comunidad las descarta como `error`.
- Catalunya no publica ámbito; se asigna `VOLUNTARIADO_Y_PARTICIPACION_COMUNITARIA`
  a todas (las ONGD podrían encajar mejor en `CULTURA_Y_DESARROLLO_COMUNITARIO`).
- Los duplicados de Canarias y la C. Valenciana son la misma entidad en varias
  áreas/sectores: se pierde el ámbito de las repeticiones.
