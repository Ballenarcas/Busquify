# Busquify archivo por archivo

Qué hace cada archivo, cómo lo hace y **por qué se ha hecho así**, en el orden en que un registro recorre el sistema: fichero de origen → extractor (carga + mapping) → loader → almacén → API → frontend.

Cada sección termina con un apartado **«Por qué así»** con las decisiones de diseño y, cuando la hay, la alternativa que se descartó. Son las respuestas a las preguntas «¿y por qué no…?» de la demo.

Para la visión de conjunto, ver [explicacion-general.md](explicacion-general.md).

---

## Mapa rápido

```
data/raw/{fuente}/fichero        (1) datos de origen
        │
backend/app/aplicacion/extractores/      (2) cargar(): fichero -> list[dict]
                                 (3) extraer(): registro -> esquema global  [semántico]
        │   ├── comun.py             validaciones y reparaciones
        │   ├── backend/app/servicios/conversor/utm.py   UTM -> WGS84
        │   └── backend/app/servicios/conversor/geocodificador.py      dirección -> coordenadas / CP (caché y validación)
        │
backend/app/aplicacion/cargar.py      (4) orquesta y cuenta
backend/app/infraestructura/persistencia/almacen.py        (5) inserta / actualiza (códigos autogenerados)
        │
backend/app/models.py + db.py    (6) almacén SQLite
        │
backend/app/interfaces/api/                 (7) API REST (FastAPI)
        │
frontend/                        (8) búsqueda, mapa y carga
```

---

## 1. Datos

| Ruta | Qué es | Cómo se usa |
| --- | --- | --- |
| `data/raw/canarias/datos-abiertos-csv-segundo-trimestre26.json` | Dataset de Canarias (JSON, 810 filas). | Se carga desde la página de carga (casilla de la fuente + Cargar), con `POST /api/load` o con `python -m app.cli reiniciar`. |
| `data/raw/catalunya/Entitats_ONGD_pretty.xml` | Dataset de Catalunya (XML, 765 `<entitat>`). | Igual. |
| `data/raw/valenciana/entidades_CV.csv` | Dataset de la Comunitat Valenciana (CSV, 1.697 filas). | Igual. Los ficheros subidos por la API de carga también se guardan aquí, con fecha delante, pero no se versionan. |
| `data/ref/municipios.csv` | Relación de municipios del INE a 1-1-2026 (`CPRO;CMUN;NOMBRE`, 8.132 filas). | Tabla de referencia **externa** para restaurar nombres de municipios (Catalunya), dar el nombre oficial (Valencia, Canarias) y deducir la provincia de un municipio. |
| `data/cache/geocode_web.json` | Caché de respuestas del visor de CartoCiudad y de las búsquedas inversas de gps-coordinates.net (Selenium). | La consulta el geocodificador antes de pedir nada por red. Se versiona para que cargar no dependa de Internet. |
| `data/demo/{canarias.json,catalunya.xml,valenciana.csv}` | Los tres datasets de la demo (12 registros cada uno). | Demo principal: vaciar la base, cargarlos y revisar los rechazados con `docs/consultas_demo.sql`. |
| `data/pruebas/*_errores.*` | Un fichero por fuente con errores puestos a propósito. Cada fila es un tipo de error. | Para enseñar el informe en la demo: `python -m app.cli cargar …`. Resultados esperados en `docs/demo.md`. |
| `data/warehouse/busquify.db` | El almacén SQLite. | Lo crea la app al arrancar. No se versiona. |

### Por qué así

- **Datasets dentro del repositorio, en `data/raw/{fuente}/`.** La demo y la carga inicial no dependen de descargar nada, y cualquiera que clone el proyecto tiene los mismos datos. Hay una subcarpeta por fuente porque la API de carga guarda ahí también los ficheros que se suben, así se sabe siempre de qué fuente es cada uno.
- **La tabla del INE como fichero local, no consultada por Internet.** Es una fuente oficial y **fechada** (1-1-2026), así que el resultado es reproducible: la misma carga da siempre lo mismo y funciona sin red. *Alternativa descartada: consultar un servicio web en cada carga, que añade una dependencia externa y resultados que pueden cambiar.*
- **La caché de geocodificación versionada.** Cada búsqueda con Selenium tarda unos segundos (más la pausa entre búsquedas): geocodificarlo todo tarda horas. Sin caché, la demo sería inviable y cada recarga volvería a cargar el servicio público. Además, las coordenadas no cambian entre ejecuciones.
- **Ficheros de errores aparte (`data/pruebas/`).** Los datasets reales no traen registros irrecuperables (0 erróneos), pero el enunciado avisa de que los de evaluación sí. Con un fichero por fuente y un error por fila se puede **enseñar** cada tipo de error y su tratamiento, de forma controlada.

---

## 2. Lectura del fichero: los wrappers (`backend/app/servicios/wrappers/`)

**Idea clave:** cada fuente tiene un **wrapper**, un servicio REST con su «API de búsqueda» (`GET /registros`), que lee el fichero de la fuente y lo sirve como JSON paginado (cada wrapper tiene su lector en su propio fichero). Es la transformación sintáctica: no interpreta ni limpia los valores, así que `_U`, `zero@gva.es` o "SantCugatdelVallès" salen tal cual y se tratan después en el extractor. `POST /registros` hace lo mismo con un fichero que se le envía, así el wrapper no comparte disco con la API de carga. Los wrappers no geocodifican: las coordenadas las piden los extractores al conversor.

| Wrapper (`canarias.py`, `catalunya.py`, `valenciana.py`) | Formato | Cómo lee |
| --- | --- | --- |
| `leer_valenciana` (Wrapper_CV) | CSV | `csv.DictReader` con `encoding="utf-8-sig"` (quita el BOM para que la primera columna sea `WKT` y no `﻿WKT`) y `newline=""` (respeta los campos entre comillas). Cada fila es un `dict` columna → valor, con `strip()` y las celdas vacías como `None`. |
| `leer_catalunya` (Wrapper_CAT) | XML | `xml.etree.ElementTree`: busca cada `<entitat>` bajo la raíz `<registre_ongd>` y hace `{hijo.tag: hijo.text}`. Los elementos vacíos (`<web/>`) dan `None`. Los saltos de línea internos (varios teléfonos) se conservan. |
| `leer_canarias` (Wrapper_CAN) | JSON | `json.load` y comprobación de que es una **lista de objetos**; si no, `ValueError`. |

### Por qué así

- **Wrappers como servicios REST, como en el diagrama del enunciado.** El extractor no lee ficheros: pide los registros a su wrapper por HTTP (`infraestructura/http.py`). Cada servicio publica su OpenAPI en `/docs`.
- **Lectura y mapping separados.** El wrapper solo lee; el extractor interpreta. Así decidir que `_U` significa «sin dato» está en un único sitio (el mapping), y la lectura se prueba por separado (`test_carga_ficheros.py`).
- **Salida común `list[dict]`.** La carga trata igual a las tres fuentes: wrapper → `preparar` → `extraer`, venga el dato de un CSV, un XML o un JSON.
- **Canarias valida la estructura al cargar.** Si el fichero no es una lista de objetos, el error es claro y aparece **antes** de procesar, no a mitad de la carga.
- **Detalles de lectura elegidos por problemas reales del fichero.** `utf-8-sig` porque el CSV trae BOM (si no, la primera columna se llamaría `﻿WKT`). `newline=""` porque hay nombres con comillas y comas dentro.
- **`ElementTree` y `csv` de la biblioteca estándar.** Los ficheros son pequeños y no hace falta nada más. *Alternativa descartada: lxml o pandas, que añaden dependencias sin aportar nada aquí.*

---

## 3. Extractores: registro → esquema global (`backend/app/aplicacion/extractores/`)

**Idea clave:** un extractor hace la transformación **semántica**. Sabe qué significa cada campo de su fuente, aplica **su** hoja de mapping (`docs/mappings/mapping_*.docx`), valida, repara y deja una incidencia por cada cosa que hace.

### `base.py`: la interfaz común

| Método | Qué hace | Cómo |
| --- | --- | --- |
| `cargar(path)` | Lee el fichero de la fuente como `list[dict]` sin interpretar valores (ver sección 2). | Abstracto: lo implementa cada fuente según su formato. |
| `clave(registro)` | Devuelve el identificador del registro **en la fuente**: `id` (CV), `n_mero_registre` (CAT), `numero_registro` (CAN). | Cada extractor lo sobrescribe. Es la clave de carga, no el código del almacén. |
| `preparar(registros, informe)` | Detecta registros repetidos en el fichero **antes** de extraer. | Agrupa por `clave()`. Si un grupo tiene más de una fila, conserva la primera y deja un **aviso** de duplicado, indicando si las filas eran idénticas o distintas. |
| `extraer(registro, informe)` | Convierte **un** registro a una entidad del esquema global. | Abstracto: lo implementa cada fuente. Devuelve el `dict` para el loader, o `None` si el registro es erróneo. |

### `dominio/normalizacion.py`: las herramientas compartidas

| Elemento | Qué hace | Cómo |
| --- | --- | --- |
| `NULOS` | Valores que significan "no hay dato": `""`, `_U`, `N/A`, `NULL`… | Conjunto que usa `texto()`. |
| `PROVINCIAS` | Tabla de provincias del INE (`"08"` → `"Barcelona"`…). | `P.nombre` sale **siempre** de aquí, así una provincia se llama igual en todas las fuentes. |
| `Incidencias` | Atajo para registrar incidencias de un registro: `inc.error(campo, msg)`, `inc.aviso(...)`, `inc.reparado(...)`. | Envuelve el informe de la carga y el `source_id` del registro. |
| `nueva_entidad(...)` | Construye el `dict` que espera el loader, con **todas** las claves. | Rellena con `None` lo no indicado y guarda el registro original en `datos_origen` (JSON) para trazabilidad. **No lleva códigos**: localidad y provincia van por nombre. |
| `texto(v)` | Limpia un valor. | `strip`, colapsa espacios y devuelve `None` si el valor está en `NULOS`. |
| `sin_tildes(v)` / `clave(v)` | Formas de comparación. | NFKD + quitar diacríticos. `clave` además quita espacios y signos y pasa a minúsculas: `"Sant Cugat del Vallès"` → `"santcugatdelvalles"`. |
| `esta_aplastado(t)` | ¿Ha perdido el texto los espacios? | No tiene espacios y hay una minúscula seguida de una mayúscula. |
| `separar_palabras(t, numeros)` | Reinserta espacios (heurística). | Inserta un espacio en los cambios minúscula→Mayúscula, después de `,` y `;` y, con `numeros=True`, entre letras y dígitos. Falla con preposiciones (`"Solidàriadel"`), por eso los extractores lo registran como **aviso**. |
| `reordenar_articulo(n)` | Formato INE → natural. | Expresión regular: `"Palmas de Gran Canaria (Las)"` o `"…, Las"` → `"Las Palmas de Gran Canaria"`; `"Hospitalet de Llobregat, L'"` → `"L'Hospitalet de Llobregat"`. |
| `_municipios()` | Carga `data/ref/municipios.csv` **una vez** (`lru_cache`). | Crea dos índices: código INE → nombre oficial, y `clave(nombre)` → código INE. Indexa también la forma con artículo pospuesto y las dos mitades de los nombres bilingües. |
| `municipio_por_nombre(n, provincias)` | Busca un municipio ignorando tildes y espacios. | `clave(n)` en el índice, opcionalmente restringido a unas provincias. Así `"VilanovailaGeltrú"` → `("08307", "Vilanova i la Geltrú")`. |
| `municipio_por_codigo(c)` | Nombre oficial a partir del código INE. | Lo usa Valencia (`cod_ine_mun` sí es INE). Canarias **no**, porque su código no es INE. |
| `codigo_postal(v, inc)` | Valida el formato del CP. | 4 dígitos → se antepone un `0` (**reparado**). Si no quedan 5 dígitos → **aviso** y `None`. |
| `telefonos(valores, inc)` | Separa, limpia y valida teléfonos. | Parte por salto de línea, `/`, `;` y `,`. Quita no-dígitos y el prefijo `34`/`0034`. 18 dígitos = dos números pegados. Válido si son 9 dígitos que empiezan por 6–9; el resto → **aviso**. |
| `poner_punto_tld(host)` | `"gmailcom"` → `"gmail.com"`. | Si el host no tiene punto y termina en un TLD conocido (`info`, `com`, `org`, `cat`, `net`, `es`, `eu`…), inserta el punto. |
| `email(v, inc, relleno)` | Valida y repara emails. | Minúsculas, quita espacios. Si está en `relleno` (`zero@gva.es`) → **aviso** y `None`. Coma en el dominio o punto perdido → **reparado**. Regex final (admite tildes: `aigües.es`). |
| `url(v, inc)` | Normaliza y repara URL. | Añade `https://` si falta (normalización, sin incidencia). Si hay que tocar el host (`www` sin punto, punto del TLD) → **reparado**. Si el host sigue sin punto → **aviso** y `None`. |
| `unir_contacto(partes)` | E.contacto. | Une teléfonos y email válidos con `" / "` sin repetir. |
| `calle_para_geocodificar(d)` | Prepara la calle para el geocodificador. | `"Calle Lomo La Plana, 28, 2º B"` → `"Calle Lomo La Plana 28"` (vía y número, sin piso). |
| `geolocalizar(inc, dir, municipio, cp, prov)` | Coordenadas para CAN y CAT. | Llama al geocodificador. Si solo encuentra el municipio → **aviso** "coordenadas aproximadas". Si no encuentra nada → **aviso**. El CP solo se devuelve si encontró la dirección exacta. |
| `codigo_postal_por_coordenadas(...)` | CP para CV. | Geocodificación inversa. Si el CP es de otra provincia, se descarta. |
| `en_rango(lat, lon, caja)` | Validación de rango. | Comprueba que el punto cae dentro de una caja de latitud y longitud. |

### Por qué así (diseño común de los extractores)

- **Un extractor por fuente en vez de un transformador genérico.** La primera versión del proyecto tenía un único `transform.py` con listas de alias y muchos `if fuente == …`. Lo cambiamos porque:
  - cada hoja de mapping se corresponde ahora con **un** fichero de código, y se pueden leer en paralelo;
  - las reglas propias de una fuente (fusión de duplicados en Canarias, CP `00800` en Catalunya, UTM en Valencia) no caben en un transformador genérico sin llenarlo de casos especiales.
- **`dominio/normalizacion.py` para lo que es igual en todas.** Un teléfono o un email se validan igual vengan de donde vengan: se escribe una vez y se prueba una vez (`test_comun.py`).
- **Incidencias en lugar de excepciones.** Un registro malo no debe abortar la carga de los otros 1.696. El enunciado pide **informar** de los erróneos y de los reparados, así que cada decisión deja rastro y la carga sigue.
- **Tres severidades (error / reparado / aviso).** Hay que distinguir entre lo que se ha descartado, lo que se ha corregido y lo que es sospechoso. Solo se marca **reparado** lo que es seguro (validado contra una tabla oficial o un dominio cerrado); lo heurístico es **aviso**. Así el número de reparados del informe es honesto.
- **Normalizar no es reparar.** Añadir `https://` o quitar `(34)` no corrige ningún error, es dar formato. Contarlo como reparación inflaría el informe: por ejemplo, contar la conversión UTM marcaba como reparados los 1.697 registros de Valencia.
- **Duplicados en `preparar()`, antes de extraer.** Un duplicado solo se ve **comparando** registros entre sí, no mirando cada uno por separado.
- **`nueva_entidad()` con todas las claves.** Es el contrato fijo con el loader: un extractor no puede olvidarse de un campo. `datos_origen` guarda el registro original para poder auditar cualquier reparación.
- **La entidad lleva la localidad y la provincia por nombre, sin códigos.** Los códigos los asigna el almacén (ver sección 5), así que el extractor solo sabe nombres.
- **`PROVINCIAS` en el código y municipios en un fichero.** Las 52 provincias no cambian y caben en un diccionario. Los 8.132 municipios cambian (fusiones, cambios de nombre) y vienen de una publicación fechada del INE.
- **Las reparaciones de municipios, contra la tabla oficial.** Restaurar «VilanovailaGeltrú» comparándolo con el INE es **verificable**. Separar palabras a ojo no lo es. Por eso unas cuentan como reparado y otras como aviso.

### `valenciana.py`: Comunitat Valenciana

| Paso | Qué hace | Cómo |
| --- | --- | --- |
| `clave` | Identificador de carga. | Columna `id`. |
| Nombre | Obligatorio. | Vacío → **error**, registro descartado. |
| Provincia | Valida que el centro es de la Comunitat. | Los 2 primeros dígitos de `cod_ine_mun` deben ser `03`, `12` o `46`; si no → **error**. Si no coinciden con la columna `provincia` → **aviso** (manda el código). |
| `_ambito` | Mapping del ámbito. | `AMBITO_POR_SECTOR` da el valor base. `AMBITO_POR_TIPO_CENTRO` aplica las excepciones: el taller prelaboral → EMPLEO; centros sociales y clubs de convivencia → CULTURA (solo si el sector es población general); si el tipo de centro contradice al sector (CEEM con sector discapacidad), prevalece el tipo + **aviso**. Sector desconocido → `INCLUSION_SOCIAL` + **aviso**. |
| `_coordenadas` | UTM → WGS84. | Lee `x_25830`/`y_25830`; si faltan, los saca del `WKT` con una regex (**reparado**). Llama a `utm_to_wgs84(x, y, 30)` y valida con `CAJA_CV`; fuera de rango → **aviso** y sin coordenadas. |
| CP | El origen no lo tiene. | `codigo_postal_por_coordenadas` (geocodificación inversa). |
| Descripción | E.descripción. | `"<tipo_centro>. Titular: <entidad>"`. |
| Contacto | E.contacto. | `telefonos([telefono])` + `email(..., relleno=("zero@gva.es",))`. |
| Localidad | L.nombre. | Nombre oficial INE por `cod_ine_mun` (que sí es INE), o el del origen como respaldo. |

**Por qué así (Valencia)**

- **Clave `id` y no `ni_centro`.** `ni_centro` viene vacío en 32 filas y repetido en 13 (centros distintos con el mismo número). `id` es único.
- **`tipo_centro` puede prevalecer sobre `sector`.** El tipo de centro es más específico: un «taller prelaboral de inserción social» es empleo, aunque su sector sea «población en general». Cuando el tipo contradice al sector (un CEEM con sector discapacidad), se usa el tipo y se avisa, porque es una incoherencia del origen. Mandar los centros sociales a CULTURA es una decisión de grupo y está justificada en la hoja de mapping.
- **Sector desconocido → `INCLUSION_SOCIAL` + aviso, no error.** El dataset es de «centros inclusivos», así que es el valor genérico más fiel. Descartar un centro válido solo por una categoría nueva perdería datos.
- **`zero@gva.es` se trata como relleno.** Aparece en 413 centros distintos: es un buzón genérico de la Generalitat, no el contacto de la entidad.
- **El CP sale de la geocodificación inversa.** El origen no tiene CP pero sí coordenadas exactas, así que el CP del punto es la mejor fuente disponible. Se descarta si es de otra provincia.
- **Caja de validación de coordenadas.** Detecta los errores de rango (por ejemplo, un punto en el mar) que una conversión correcta de valores erróneos no detectaría.
- **Nombre oficial del INE por `cod_ine_mun`.** Ese campo **sí** es el código INE (comprobado), así que da el nombre oficial y la misma localidad se escribe igual en todas las fuentes.

### `catalunya.py`: Catalunya

| Paso | Qué hace | Cómo |
| --- | --- | --- |
| `clave` | Identificador de carga. | `n_mero_registre` sin el punto de millares (`"1.005"` → `"1005"`). |
| `_separar` | Nombre y dirección sin espacios. | Si el texto no tiene espacios, `separar_palabras` + **aviso** "revisar" (es heurística). |
| `_municipio` | Restaura el municipio. | `municipio_por_nombre` en las provincias catalanas. Si lo encuentra → nombre oficial (**reparado**) y código INE. Si no, heurística + **aviso**. |
| `_codigo_postal` | Valida el CP con la provincia. | Formato con `comun.codigo_postal`. Prefijo inexistente (`00800`) → se sustituye por la provincia del municipio, `08800` (**reparado**). CP de otra provincia (`28003`) → **aviso**, se mantiene. CP que no corresponde a la provincia del municipio → **aviso**. |
| Provincia | P.nombre. | Prefijo del municipio INE o, si no se reconoce, el del CP (ya reparado) → tabla `PROVINCIAS`. El CP es lo que menos pesa. |
| Ámbito | E.ambito. | El origen no clasifica por colectivo: elegido por IA (Gemini o Claude) entre los 12 ámbitos a partir del nombre, la naturaleza y la web; con caché en `data/cache/ambitos.json` y `VOLUNTARIADO_Y_PARTICIPACION_COMUNITARIA` si no hay IA. |
| Descripción | E.descripción. | `NATURALESA`: diccionario cerrado con los 12 valores y sus espacios (`"AssociacióEstatal"` → `"Associació Estatal"`). Reparación exacta. |
| Contacto, URL | Emails y webs sin puntos. | `telefonos` (fijo + móvil, varios por campo), `email` y `url` de `comun`. |
| Coordenadas | No vienen en el origen. | El wrapper las pide al conversor (CartoCiudad). `comprobar_codigo_postal`: si CartoCiudad da el CP del portal y no coincide con el del origen, se corrige (**reparado**); si el origen no tenía CP, se usa (**aviso**). |

**Por qué así (Catalunya)**

- **Clave sin el punto de millares.** «1.005» y «1005» son el mismo registro escrito de dos formas: si no se normaliza, un duplicado pasaría desapercibido.
- **Nombre y dirección: aviso, no reparado.** La separación de palabras falla con las preposiciones («Solidàriadel Vallès»). Se aplica porque mejora la legibilidad y la búsqueda, pero no se presenta como corrección segura.
- **`naturalesa` sí se repara.** Es un dominio cerrado de 12 valores: se puede escribir la tabla exacta.
- **Ámbito elegido por IA.** El origen no tiene ningún campo que clasifique por colectivo. La IA solo puede responder uno de los 12 ámbitos (salida JSON con un enum, comprobada al leerla), clasifica por lotes y guarda cada resultado en caché, así que la recarga es determinista. Sin IA se asigna VOLUNTARIADO, coherente con cómo clasifica Canarias la cooperación internacional.
- **CP `00800` → `08800` usando el municipio.** Solo está mal el prefijo de provincia (no existe la provincia 00). El resto de dígitos son plausibles y el municipio, verificado en el INE, dice cuál es la provincia. Sin municipio reconocido, no se inventa: aviso y CP descartado.
- **CP de otra provincia (`28003`): se mantiene con aviso.** Es un CP válido de una entidad con sede en Madrid, no un error de formato.
- **Puntos de emails y webs: reparación por TLD conocido.** En ninguna de las 611 webs se conservan los puntos. Insertar el punto antes de un TLD conocido es una regla segura. Lo que no se puede recuperar (subdominios) se avisa.

### `canarias.py`: Canarias

| Paso | Qué hace | Cómo |
| --- | --- | --- |
| `preparar` | **Fusiona** los duplicados. | Agrupa por `numero_registro`. Cada grupo de más de una fila es la misma entidad inscrita en varias subáreas: guarda todas las filas en `_filas` y deja un **aviso** (dice si los nombres difieren). |
| `_ambito` | Mapping del ámbito. | Por `area_id` (`AMBITO_POR_AREA`). El área `08` "Varios" se decide por `subarea_id` (`AMBITO_POR_SUBAREA_08`). Sin `area_id`, se usa el nombre (`AREA_POR_NOMBRE`). Valor desconocido → VOLUNTARIADO + **aviso**. Con filas fusionadas, se queda con el ámbito más específico (el primero distinto de VOLUNTARIADO). |
| `_descripcion` | E.descripción. | Subárea (o área si es `_U`). En las fusionadas, las subáreas unidas con `"; "`. Corrige `"SociO-"` → `"Socio-"`. |
| `_direccion` | E.dirección. | Expande el tipo de vía (`TIPOS_VIA`: `Avda` → `Avenida`…). Quita `C/` del nombre. No repite el tipo si el nombre ya empieza por él, ni el número si ya termina con él → **reparado**. Sin tipo de vía → **aviso**. |
| `_provincia` | P.nombre. | `direccion_provincia_id`. Si es `_U`, el prefijo de `direccion_municipio_id` (**reparado**). Municipio de otra provincia → **aviso**. Fuera de 35/38 → **aviso**, se mantiene. |
| `_municipio` | L.nombre. | **`direccion_municipio_id` no es el código INE** (35001 es Las Palmas; en el INE es Agaete), así que se busca **por nombre** en la tabla del INE y se usa el oficial. Si no está, `reordenar_articulo`. `_U` → **aviso** y sin localidad. |
| Contacto, URL | E.contacto, E.URL. | `telefonos(telefono_1, telefono_2)` (quita `(34)`), `url(pagina_web)`. |
| Coordenadas y CP | No vienen en el origen. | `geolocalizar`. El CP sale de la geocodificación si se encontró la dirección exacta. |

**Por qué así (Canarias)**

- **Fusionar los duplicados en lugar de quedarse con uno.** Las 61 filas extra son la misma entidad inscrita en varias subáreas: descartarlas perdería información. El esquema global solo admite un ámbito, así que se elige el más específico y el resto va a la descripción.
- **Ámbito por `area_id`/`subarea_id` y no por nombre.** Los códigos son estables. Los nombres traen variaciones de mayúsculas y tildes («SociO-Culturales»).
- **El área «Varios» se reparte por subárea.** Si no, el 58 % de Canarias acabaría en un único ámbito y el filtro por ámbito no serviría.
- **El área 09 «Voluntariado» va entera a VOLUNTARIADO.** Son entidades de voluntariado: ese es su ámbito, y la subárea (el campo en el que actúan) pasa a la descripción.
- **El municipio se busca por nombre, no por código.** Al cruzar con el INE comprobamos que `direccion_municipio_id` es una numeración propia: 0 de 802 coincidencias (35001 = Las Palmas en la fuente, Agaete en el INE). Usarlo como código INE daba nombres equivocados. Solo se usa su prefijo, que sí es la provincia.
- **Se expanden los tipos de vía y se eliminan las repeticiones.** «Avda Avenida De Escaleritas 64 64» no se puede geocodificar ni es legible. Las abreviaturas también confunden al geocodificador.
- **Las entidades con sede fuera de Canarias se mantienen.** Están inscritas en el registro canario aunque tengan la sede en Madrid: son datos correctos, no errores. Se avisa por si se quiere filtrar.

### `__init__.py`

`get_extractor(fuente)`: diccionario `fuente → clase`. Lanza `ValueError` si la fuente no existe.

---

## 4. Geolocalización (`backend/app/servicios/conversor/`)

| Archivo | Qué hace | Cómo |
| --- | --- | --- |
| `servicios/conversor/utm.py` | `utm_a_wgs84(x, y, huso)` → `(lat, lon)` o `None`. | Con `pyproj`: `Transformer.from_crs(25800 + huso, 4326, always_xy=True)` (ETRS89 UTM → WGS84). El transformador se cachea. El conversor lo expone en `GET /utm`. |
| `servicios/conversor/geocodificador.py` | Geocodificación con Selenium sobre el visor de CartoCiudad (y gps-coordinates.net para la inversa): scrapers, caché y validación de resultados. | Ver los detalles a continuación. |

Detalles de `servicios/conversor/geocodificador.py`:

- **`buscar(calle, municipio, cp, provincia, provincia_codigo)`**:
  - 1.º `"calle, CP municipio, provincia, España"` → precisión "direccion" (solo si el resultado trae CP: sin CP la web ha devuelto el municipio);
  - 2.º `"municipio, provincia, España"` → precisión "municipio".
  - **Descarta** un resultado si su CP es de otra provincia, o si se buscó una calle y apareció en **otro municipio** (`_mismo_municipio`: "Fonollar 14, Barcelona" encontrado en Badalona es un falso positivo).
- **`codigo_postal_inverso(lat, lon)`**: el visor de CartoCiudad no tiene búsqueda inversa, así que se usa gps-coordinates.net (`ScraperGpsCoordinates`: rellena latitud y longitud y pulsa «Get Address») → CP de la dirección devuelta.
- **`_consultar(texto, municipio)`** (y `_pedir`, común con la inversa):
  - la clave es `cartociudad|search|<texto>|<municipio>` o `reverse|<lat>,<lon>`;
  - si está en la caché, la devuelve sin red;
  - si no, y la geocodificación está activa: pregunta al visor con Selenium (`ScraperCartoCiudad`, con una pausa de 1 s entre búsquedas): escribe el texto en el buscador, lee de la pantalla la lista de candidatos del autocompletado, pulsa el del municipio buscado (si hay varios, el del mismo número de portal) y lee las coordenadas del globo que aparece en el mapa (`Lon: … Lat: …`). Si el candidato es un municipio, el visor no muestra globo: se activa su herramienta "Obtener dirección en un punto del mapa" y se pulsa el centro del mapa. El visor no muestra el CP: el de una calle se obtiene después por geocodificación inversa en gps-coordinates.net. Guarda lat, lon, la dirección y el municipio.
  - Las respuestas «no encontrado» también se cachean. Los fallos del navegador o de la red no; y un lugar fuera de España se trata como fallo del scraper.
- **`guardar()`**: escribe la caché cada 25 consultas nuevas y al final de cada carga (escritura atómica: fichero `.tmp` + `replace`).
- **`get_geocodificador()`**: instancia única (`lru_cache`) configurada con `Settings`.

### Por qué así

- **`pyproj` para la conversión UTM.** Es la librería de referencia (PROJ): es exacta, no necesita red y es determinista. Va dentro del conversor de coordenadas (servicio HTTP del diagrama), junto a la geocodificación con Selenium. *Para la conversión UTM no se usa Selenium: pyproj es exacto y no necesita red.*
- **Selenium sobre el visor de CartoCiudad para geocodificar.** Es la técnica del material de apoyo de la asignatura: automatizar una web de geocodificación como lo haría una persona. CartoCiudad es el callejero oficial del IGN, gratuito y sin clave. El scraper (`ScraperCartoCiudad`) solo lee lo que se ve en la pantalla (lista de candidatos y globo del mapa con las coordenadas), como lo haría una persona; necesita Chrome (por defecto) o Edge (`GEOCODIFICADOR_NAVEGADOR`), sin ventana salvo con `GEOCODIFICADOR_HEADLESS=false`. Si la fuente trae CP (CAT), manda el del origen ya validado; si no coincide con el geocodificado solo se avisa. Para el CP a partir de coordenadas (CV, y calles de CAN encontradas en el visor), que el visor no muestra, se usa gps-coordinates.net (`ScraperGpsCoordinates`), que quita con JavaScript el aviso de cookies y descarta cualquier resultado fuera de España. *Alternativas descartadas: la API de Nominatim (más rápida y estable, pero no es la técnica pedida) y Google Geocoding (clave de pago y no permite guardar los resultados).*
- **Geocodificar en la carga, no al consultar.** El enunciado pide que las entidades estén **en el almacén** con su longitud y latitud. Así la búsqueda por zona del mapa (`bbox`) funciona con SQL y consultar no depende de la red.
- **Dos intentos (dirección → municipio).** Una coordenada aproximada **marcada con aviso** es más útil que ninguna: la entidad aparece en el mapa en su municipio y el informe dice que no es exacta.
- **Descartar falsos positivos (otra provincia u otro municipio).** Un geocodificador devuelve «lo más parecido», aunque esté en otra ciudad. Preferimos una coordenada aproximada correcta a una exacta equivocada.
- **Caché pequeña, escrita cada 25 consultas y de forma atómica.** Guardar solo lat, lon, CP y ciudad deja un fichero pequeño que se puede versionar. Guardar cada 25 no pierde el trabajo si la carga se interrumpe. La escritura atómica evita un fichero corrupto. Las respuestas vacías se cachean para no repetir consultas que ya fallaron. Los errores de red no se cachean, para reintentarlos.
- **Pausa de 1 s entre búsquedas y un solo navegador reutilizado.** Para no saturar la web, y porque abrir un navegador por búsqueda multiplicaría el tiempo.
- **Se puede desactivar (`GEOCODIFICACION_ACTIVA=false`).** Los tests y las cargas sin red deben ser deterministas y rápidos.

---

## 5. ETL: orquestación, informe y carga (`backend/app/etl/`)

| Archivo | Qué hace | Cómo |
| --- | --- | --- |
| `dominio/informe.py` | Estructuras del informe. | `Incidencia(mensaje, severidad, source_id, campo)` y `PipelineReport(total, correctos, reparados, erroneos, duplicados, incidencias)`, con `add()`. |
| `aplicacion/cargar.py` | `cargar_fuente(fuente, fichero, origen=…, almacen=…, conversor=…, clasificador=…)`: **el corazón del flujo**, solo con puertos. | Ver los pasos a continuación. |
| `infraestructura/persistencia/almacen.py` | Inserta o actualiza en el almacén. | Ver los detalles a continuación. |

Pasos de `cargar_fuente`:

1. Crea una fila en `cargas` con estado `en_curso`.
2. El wrapper de la fuente sirve los registros por HTTP (`WrappersHTTP.registros`) → `total = len(registros)`.
3. `extractor.preparar(...)` → `duplicados = total − len(registros)`.
4. Por cada registro:
   - recuerda cuántas incidencias había;
   - llama a `extraer`;
   - mira las **nuevas** incidencias de ese registro. Si devuelve `None` o hay un `error` → `erroneos += 1`;
   - si no, `upsert_entidad` dentro de un **savepoint** (`begin_nested`): si falla la base de datos, solo se deshace ese registro;
   - `correctos += 1` y, si hubo algún `reparado`, `reparados += 1`.
5. Estado `completada` (o `fallida` si no se pudo cargar nada o el fichero es ilegible).
6. En `finally`: guarda la caché del geocodificador y los totales e incidencias (JSON) en `cargas`.

Detalles de `infraestructura/persistencia/almacen.py`:

- `obtener_provincia(nombre)` busca la provincia por nombre o la crea.
- `obtener_localidad(nombre, provincia)` busca por (nombre, provincia) o la crea.
- Al crear, `flush()` hace que la base de datos asigne el **código autogenerado**.
- `upsert_entidad(data)` busca la entidad por `(fuente, source_id)`: si existe, la actualiza (conserva su `cod_entidad`); si no, la crea. Después le asigna su localidad.

### Por qué así

- **El pipeline separado de los extractores.** Contar, gestionar transacciones y guardar el historial es igual para todas las fuentes. Los extractores solo se ocupan del mapping.
- **El informe cuadra por construcción.** `total` se mide **antes** de `preparar()` y `duplicados` es la diferencia. Todo registro acaba como correcto, erróneo o duplicado, así que `total = correctos + erróneos + duplicados` siempre se cumple. En la versión inicial no cuadraba: Canarias decía «810 correctos» cuando en la base había 749.
- **Las incidencias de cada registro se miden contando las que había antes de llamar a `extraer`.** Así los extractores no tienen que devolver sus incidencias aparte, y el pipeline sabe si ese registro tuvo un error o una reparación.
- **Un savepoint (`begin_nested`) por registro.** Si la base de datos rechaza un registro, se deshace solo ese y la carga continúa.
- **El informe se guarda en la tabla `cargas`.** Queda un historial consultable desde la API (`/api/load/runs`) de qué se cargó, cuándo y con qué incidencias.
- **Códigos autogenerados por el almacén.** Los identificadores de las fuentes no sirven como códigos globales:
  - son de sistemas distintos y pueden chocar entre fuentes;
  - se repiten (`ni_centro` en Valencia);
  - o no son lo que parecen (el código de municipio de Canarias).

  El almacén da a cada entidad, localidad y provincia un código propio y único.
- **Identidad natural para reconocer lo que ya existe.** La entidad se reconoce por `(fuente, source_id)`, la localidad por `(nombre, provincia)` y la provincia por su nombre. Así recargar es idempotente (actualiza sin duplicar y los códigos no cambian), y una misma localidad que llega desde dos fuentes es **una** fila. La localidad incluye la provincia porque hay municipios con el mismo nombre en provincias distintas.

---

## 6. Almacén (`backend/app/`)

| Archivo | Qué hace | Cómo |
| --- | --- | --- |
| `infraestructura/persistencia/modelos.py` | Tablas del esquema global (SQLAlchemy 2). | Ver los detalles a continuación. |
| `infraestructura/persistencia/db.py` | Conexión y migración. | `engine` y `SessionLocal` a partir de `DATABASE_URL`. `migrate_schema()`: si detecta un almacén con el esquema antiguo (localidades sin provincia o entidades con columna `id`), lo rehace vacío. Si a `cargas` le falta `duplicados`, la añade. `get_session()` da una sesión por petición HTTP. |
| `config.py` | Configuración. | `pydantic-settings`: lee variables de entorno o `.env` (`DATABASE_URL`, `RAW_DATA_DIR`, `GEOCODIFICACION_ACTIVA`, `GEOCODIFICADOR_NAVEGADOR`, `GEOCODIFICADOR_HEADLESS`, `GEOCACHE_PATH`, `CONVERSOR_URL`, `WRAPPER_URLS`, `BUSQUEDA_URL`, `CARGA_URL`, `WEB_URL`, `HOST`…). |
| `interfaces/api/esquemas.py` | Contratos JSON de la API (Pydantic). | `EntidadOut`, `PaginatedEntidades`, `CargaOut`, `CargaResumen`, `IncidenciaOut`. `from_attributes=True` permite construirlos directamente desde los modelos. |

Tablas de `infraestructura/persistencia/modelos.py`:

- `Provincia(codigo autoincremental, nombre único)`.
- `Localidad(codigo autoincremental, nombre, provincia_codigo → provincias)`, única por (nombre, provincia).
- `Entidad(cod_entidad autoincremental, …, localidad_codigo → localidades)`.
  - Única por `(fuente, source_id)`. Guarda `datos_origen` para trazabilidad.
  - `id` es un **sinónimo** de `cod_entidad`, para la API.
  - Las propiedades `localidad_nombre`, `provincia_codigo` y `provincia_nombre` navegan Entidad → Localidad → Provincia (relaciones con `lazy="joined"`).
- `CargaEjecucion`: historial de cargas con los contadores y las incidencias.

### Por qué así

- **SQLite.** No necesita servidor: es un fichero, ideal para desarrollar y para la demo. Al usar SQLAlchemy, pasar a PostgreSQL es cambiar `DATABASE_URL`.
- **`Localidad → Provincia` en lugar de guardar la provincia en la entidad.** Es lo que dice el UML (`en_provincia`). Además evita la redundancia: antes la entidad guardaba la provincia por su cuenta y podía contradecir a la de su localidad.
- **`id` como sinónimo de `cod_entidad`.** El frontend y la API ya usaban `id`: el sinónimo evita romperlos y la clave primaria se llama como en el esquema global.
- **Propiedades `localidad_nombre` y `provincia_nombre`.** La API sigue devolviendo los nombres planos, aunque en la base estén en otras tablas. Las relaciones se cargan con `lazy="joined"`, en la misma consulta.
- **`migrate_schema` rehace la base en vez de migrar los datos.** Todos los datos se pueden recargar desde `data/raw/`, así que rehacer es más simple y seguro que escribir una migración para un esquema que ha cambiado tanto.
- **Configuración por variables de entorno (`pydantic-settings`).** Se cambia de base, de directorio o se desactiva la red sin tocar código. Los tests lo usan para trabajar con una base temporal y sin Internet.

---

## 7. API REST (`backend/app/api_busqueda.py`, `backend/app/api_carga.py` y `backend/app/interfaces/api/`)

| Archivo | Endpoints | Cómo |
| --- | --- | --- |
| `api_busqueda.py`, `api_carga.py` | Montan las dos APIs del back-end (:8001 y :8002), cada una en su proceso. | Usan `interfaces/api/fabrica.py`: `lifespan` al arrancar (crea las tablas y aplica `migrate_schema()`), CORS (la web está en otro origen), `/api/health` y sus routers bajo `/api`. |
| `web.py` | Sirve `frontend/` como estático (:8000). | Sin lógica: el navegador llama a las dos APIs. |
| `interfaces/api/load.py` | `POST /api/load/{fuente}`, `GET /api/load/runs` | Guarda el fichero en una carpeta temporal y lo carga con `composicion.cargar`, que lo envía al wrapper (`POST /registros`); devuelve el informe. `runs` lista el historial de `cargas`. |
| `interfaces/api/search.py` | `GET /api/search`, `GET /api/search/geojson` | Construye un `select(Entidad)` con filtros: nombre, ámbito, CP, dirección y fuente con `ilike`; localidad y provincia **a través de las relaciones** (`Entidad.localidad.has(...)`); `bbox` para el mapa. Paginado, o como GeoJSON. |
| `interfaces/api/health.py` | `GET /api/health` | Hace `SELECT 1` y devuelve el estado del servicio y de la base de datos. |

Swagger, generado automáticamente: `http://127.0.0.1:8001/docs` (búsqueda) y `http://127.0.0.1:8002/docs` (carga).

### Por qué así

- **FastAPI.** Genera la documentación Swagger (`/docs`) automáticamente a partir del código, lo que cubre el «documentar todas las API» del enunciado sin mantenerla a mano. Además valida las peticiones con Pydantic.
- **El fichero subido se guarda con fecha delante.** Queda constancia de qué fichero exacto produjo cada carga, y dos subidas con el mismo nombre no se pisan.
- **El frontend lo sirve la misma aplicación.** Un único proceso que arrancar, sin problemas de CORS ni un despliegue aparte.
- **El mapa no geocodifica.** Las coordenadas se obtienen en la carga (R5 rechaza las entidades sin ellas), así que el mashup solo consume la API de búsqueda.

---

## 8. Línea de comandos (`backend/app/cli.py`)

| Orden | Qué hace | Cómo |
| --- | --- | --- |
| `python -m app.cli reiniciar [--detalle]` | Vacía el almacén y carga los tres datasets. | `drop_all` + `create_all` y `composicion.cargar` por fuente (el wrapper sirve su dataset). Imprime los totales, si cuadra y el resumen de incidencias por severidad y campo. |
| `python -m app.cli cargar <fuente> <fichero>` | Carga un fichero e imprime **todas** sus incidencias. | Para enseñar los ficheros de `data/pruebas/` en la demo. |

### Por qué así

- **Una línea de comandos además de la web.** En la demo enseña el informe completo con todas las incidencias, sin depender del navegador. `reiniciar` deja la base en un estado conocido en un solo paso antes de empezar.

---

## 9. Frontend (`frontend/`)

| Archivo | Qué hace | Cómo |
| --- | --- | --- |
| `index.html` + `js/search.js` | Formulario de búsqueda y lista de resultados. | `buildSearchParams()` convierte el formulario en una query string → `GET /api/search` → `renderResults()` pinta las tarjetas y llama al mapa. |
| `js/map.js` | Mapa con OpenLayers. | Mashup independiente del buscador: al abrir la página pide a la API de búsqueda todas las entidades (`/search/geojson`) y pinta un punto por cada una; al pasar el ratón por un punto muestra su información. Las búsquedas del formulario no lo cambian. |
| `load.html` + `js/load.js` | Formulario de carga e historial. | Envía el fichero con `FormData` a `POST /api/load/{fuente}`, muestra el informe y recarga `GET /api/load/runs`. |
| `js/api.js` | `apiRequest(path)`. | `fetch` a `/api` con gestión de errores (muestra el `detail` de FastAPI). |
| `css/styles.css` | Estilos. | — |

### Por qué así

- **HTML y JavaScript sin compilación, OpenLayers por CDN.** El foco de la asignatura es la integración de datos, no el desarrollo web. OpenLayers es además el material de mapas que da la asignatura.

---

## 10. Tests (`backend/tests/`): 101 tests, sin red

| Archivo | Qué comprueba |
| --- | --- |
| `conftest.py` | Prepara el entorno: base de datos temporal, `RAW_DATA_DIR` vacío (la app no autocarga), geocodificación desactivada con una caché vacía propia, fixtures `sesion` (SQLite en memoria) e `informe`. |
| `fixtures/` | Registros **reales** de cada fuente, elegidos por su problema concreto, más registros rotos añadidos a propósito. |
| `test_carga_ficheros.py` | Que `cargar` de cada extractor devuelve los campos del origen sin interpretarlos, y que Canarias rechaza un JSON que no es lista. |
| `test_comun.py` | Cada reparación con casos reales: teléfonos, emails, URL, CP, separación de palabras, artículo pospuesto, tabla del INE. |
| `test_geocoder.py` | Con un geocodificador falso: descarte de la calle homónima y de otra provincia, y uso de la caché. |
| `test_extractor_{valenciana,catalunya,canarias}.py` | El mapping atributo por atributo, el ámbito valor por valor, las incidencias esperadas y que el informe cuadra. |
| `test_pipeline.py` | Que recargar no duplica, que los códigos son autogenerados y estables, que localidades y provincias se comparten (Madrid desde dos fuentes es una sola), el historial, que un fichero roto da "fallida", y la API de carga. |
| `test_health.py`, `test_search.py` | Estado del servicio y búsqueda con el almacén vacío. |

### Por qué así

- **Fixtures con registros reales.** Prueban el comportamiento con los datos de verdad. Un test con datos inventados puede pasar mientras el código falla con el dataset real. De hecho, los tests iniciales usaban campos que no existen en ningún fichero.
- **Registros rotos añadidos a propósito.** Los datasets reales no tienen todos los casos (por ejemplo, un registro sin nombre), y los de evaluación sí los tendrán.
- **Sin red.** Los tests son rápidos (menos de 2 s) y deterministas. El geocodificador se prueba con un sustituto que devuelve respuestas controladas, incluida una calle homónima en otro municipio.
- **El nombre de cada test enuncia la regla** (`test_cp_con_provincia_inexistente_reparado`). Son documentación ejecutable y sirven en la demo para responder «¿cómo sabéis que funciona?».

---

## 11. Documentación (`docs/`)

| Archivo | Contenido |
| --- | --- |
| `esquemas/` | Esquemas **inferidos** de las fuentes: `catalunya.xsd`, `canarias.schema.json`, `valenciana.md`. Validan los ficheros reales tal y como llegan. |
| `mappings/mapping_{CV,CAT,CAN}.docx` | Hojas de mapping en la plantilla de la asignatura: atributo global ↔ campo origen ↔ transformación ↔ comentario, con el ámbito valor por valor. |
| `esquema-global.md` | El almacén y el resumen de mappings. |
| `arquitectura.md` | Diagrama de componentes, severidades y decisiones. |
| `api.md` | Referencia de la API. |
| `demo.md` | Guion de la demo: reparto, comandos, resultados esperados de los ficheros de errores y preguntas probables. |
| `explicacion-general.md` | Visión de conjunto con un registro seguido de principio a fin. |
| `archivos.md` | Este documento. |
