# Guion de la demo: Entregable 1

Duración orientativa: 15 minutos y preguntas. **Cada persona explica su parte sin leer el código.**

## Antes de empezar

1. Rellenar "Equipo de prácticas" en las tres hojas de `docs/mappings/`.
2. Tener abiertos el terminal en `backend/`, VS Code con el proyecto, Swagger (`/docs`) y las hojas de mapping.
3. Comprobar que la caché de geocodificación está subida (`data/cache/geocode_web.json`): sin ella cada
   búsqueda abre la web con Selenium y tarda unos segundos.
4. Tener abierto un visor de SQLite (DB Browser for SQLite o una extensión de VS Code) con
   `docs/consultas_demo.sql`.

## Servicios

Los extractores leen los datos a través de los wrappers y el conversor, que son servicios aparte
(diagrama de arquitectura). Antes de cualquier carga, en una terminal propia desde `backend/`:

```powershell
python -m app.lanzador
```

Deja en marcha el conversor (8100), Wrapper_CAN (8101), Wrapper_CAT (8102), Wrapper_CV (8103) y la
API con la web (8000). Cada uno tiene su `/docs`: en la demo se puede abrir
`http://127.0.0.1:8102/docs` y probar `GET /registros` para enseñar el XML de Catalunya como JSON.

## Ficheros de evaluación (instrucciones PostDemo)

Para cada extractor, a partir de una base de datos vacía, `Informe_XXX.txt` (correctos, reparados con
error y acción, rechazados con error) y `Datos_XXX.txt` (tablas resultantes). Con los servicios en
marcha, desde `backend/`:

```powershell
python -m app.cli exportar canarias   ..\data\demo\originales\datos-abiertos-csv-segundo-trimestre26.json ..\entrega1
python -m app.cli exportar catalunya  ..\data\demo\originales\Entitats_ONGD_pretty.xml ..\entrega1
python -m app.cli exportar valenciana ..\data\demo\originales\entidades_CV.csv ..\entrega1
```

Cada exportación usa su propia base SQLite nueva y vacía (no toca `data/warehouse/busquify.db`).

## Demo principal: ejecutar los extractores y revisar la BD

Lo que pide el profesor: vaciar el almacén, ejecutar los extractores, mirar la base de datos y
explicar por qué se rechazan los registros rechazados. Se usan los tres datasets de
`data/demo/` (12 registros cada uno). Desde `backend/`:

```powershell
# 1. Vaciar el almacén (se recrea vacío en la primera carga)
Remove-Item ..\data\warehouse\busquify.db -ErrorAction SilentlyContinue

# 2. Sin red: coordenadas y ámbitos de Catalunya salen de data/cache/
$env:GEOCODIFICACION_ACTIVA = "false"; $env:CLASIFICACION_IA_ACTIVA = "false"

# 3. Ejecutar los extractores
python -m app.cli cargar canarias   ..\data\demo\canarias.json
python -m app.cli cargar catalunya  ..\data\demo\catalunya.xml
python -m app.cli cargar valenciana ..\data\demo\valenciana.csv
```

Para enseñar Selenium en directo, quitar `GEOCODIFICACION_ACTIVA=false` y cargar un fichero cuyas
direcciones no estén en la caché: con `GEOCODIFICADOR_HEADLESS=false` se verá el navegador trabajar (unos segundos por entidad).

`python -m app.cli reiniciar` carga ahora los datasets de `data/demo/` (los completos siguen en `data/raw/`).

**Desde la web (entrega 2):** con `python -m app.lanzador`, en `http://127.0.0.1:8000/load.html` se pulsa
«Borrar almacén de datos», se marcan las fuentes y se pulsa «Cargar»: cada fuente muestra sus cifras
y su tabla de incidencias, con los rechazados primero. Los botones cargan por defecto los datasets de `data/demo/` (`canarias.json`, `catalunya.xml`, `valenciana.csv`); para usar otros, `RAW_DATA_DIR` en `.env`.
En `/` el mapa enseña todas las entidades cargadas (al pasar el ratón por un punto se ve su información); el buscador, aparte, da la lista de resultados.

Resultado esperado (consulta 1 de `consultas_demo.sql`):

| Fuente | Total | Correctos | Erróneos | Duplicados |
| --- | --- | --- | --- | --- |
| Canarias | 12 | 9 | 1 | 2 |
| Catalunya | 12 | 9 | 1 | 2 |
| C. Valenciana | 12 | 10 | 0 | 2 |

### Rechazados (consulta 2) y por qué

| Fuente | Registro | Motivo | Por qué no se puede reparar |
| --- | --- | --- | --- |
| Canarias | `ERE2026CA00016` | `denominacion` vacía | El nombre es obligatorio en el esquema global y ningún otro campo lo da. |
| Catalunya | `612` | `<nom_de_l_entitat />` vacío | Igual: sin nombre no hay entidad. |

Los rechazados no están en `entidades`: quedan en `cargas.incidencias` con severidad `error`.
Para enseñar qué traían, buscar su `source_id` en el fichero de `data/demo/`.

### Lo que NO se rechaza aunque tenga errores

| Fuente | Registro | Error | Qué hace el extractor |
| --- | --- | --- | --- |
| Las tres | 2 por fuente | Clave repetida (consulta 3) | Canarias fusiona las filas; CAT y CV conservan la primera. Cuentan en `duplicados`, no en `erróneos`. |
| Canarias | `ERE2003CA00013`, `ERE2009CA00012` | Provincia `99` / `_U` | **reparado**: provincia 38 deducida del municipio |
| Canarias | `ERE2021TF00137` | Municipio `35030` en provincia 38 | **aviso** semántico |
| Canarias | `ERE2022TF00012` | `Calle Calle Alcalde…` | **reparado**: tipo de vía repetido |
| Catalunya | `110` | CP `8006` | **reparado**: `08006` |
| Catalunya | `476` | CP `99033` | **reparado**: `08033` (provincia del municipio) |
| Catalunya | `324` | CP `17012` (Girona) en Barcelona | **reparado**: `08012` (el municipio, validado con el INE, manda) |
| Catalunya | todos | Textos, emails y webs sin espacios ni puntos | **reparado** (municipio INE, email, web) y **aviso** (nombre y dirección, heurística) |
| C. Valenciana | `364` | `POINT (9999999 9999999)` | Coordenadas fuera de la Comunitat: se descartan y se geocodifica la dirección (**reparado**) |
| C. Valenciana | `1645` | `y_25830` vacío | **reparado**: coordenadas desde el `WKT` |
| C. Valenciana | `207` | Dénia (INE `03063`) con provincia València | **aviso**: manda el código INE |
| C. Valenciana | `66`, `1120`, `207`, `1645` | `zero@gva.es` | **aviso**: email de relleno descartado |

Consultas 5 y 6: lo que entró y cada entidad con su localidad y provincia. La base solo admite los
12 ámbitos (restricción `CHECK`).

Para enseñar después la web (`http://127.0.0.1:8000`), arrancar ya con la base cargada:

```powershell
python -m app.lanzador        # web (8000), búsqueda (8001), carga (8002), conversor (8100) y wrappers (8101-8103)
```

## Reparto

| Persona | Parte | Qué enseña | Ficheros |
| --- | --- | --- | --- |
| 1 | Esquemas y arquitectura | Esquemas inferidos; el extractor carga directamente cada fichero (`cargar`) sin limpiar valores (`_U` pasa tal cual) | `docs/esquemas/`, `aplicacion/extractores/base.py` |
| 2 | Comunitat Valenciana | Hoja de mapping CV; ámbito por sector y excepciones por tipo de centro; conversión UTM → WGS84; CP por geocodificación inversa | `mapping_CV.docx`, `aplicacion/extractores/valenciana.py` |
| 3 | Catalunya | Hoja de mapping CAT; textos sin espacios; municipios con la tabla del INE; email y web sin puntos; CP `00800` | `mapping_CAT.docx`, `aplicacion/extractores/catalunya.py` |
| 4 | Canarias | Hoja de mapping CAN; ámbito por área y subárea; fusión de duplicados; direcciones repetidas; provincia `_U` | `mapping_CAN.docx`, `aplicacion/extractores/canarias.py` |
| 5 | Calidad, geocodificación y tests | Severidades e informe que cuadra; geocodificador con caché y descarte de falsos positivos; `python -m pytest -v` | `dominio/normalizacion.py`, `backend/app/servicios/conversor/geocodificador.py`, `tests/` |

## Desarrollo

1. **Arquitectura (persona 1, 1 min).** Diagrama de `docs/arquitectura.md`: 5 API en procesos distintos (búsqueda, carga y un wrapper por fuente); cada wrapper sirve su fuente en JSON, y cada extractor aplica su mapping y pide las coordenadas al conversor (`extraer`). Capas de clean architecture.
2. **Carga de ficheros (persona 1).** Enseñar `cargar` en los tres extractores (CSV, XML y JSON) y `python -m pytest tests/test_carga_ficheros.py -v`.
3. **Mapping + carga en vivo (personas 2, 3 y 4).** Cada uno enseña su hoja y carga su fichero de errores:

```powershell
python -m app.cli cargar valenciana ..\data\pruebas\cv_errores.csv
python -m app.cli cargar catalunya  ..\data\pruebas\cat_errores.xml
python -m app.cli cargar canarias   ..\data\pruebas\can_errores.json
```

4. **Calidad (persona 5).** Ejecutar los tests y explicar un test por tipo de error.
5. **Resultado.** Abrir `http://127.0.0.1:8000`: las entidades de las tres fuentes en el mapa.

## Ficheros de errores (`data/pruebas/`)

Cubren los tipos de error del enunciado: formato, nulos, rango, duplicados y semánticos.

### `cv_errores.csv` → total 11, correctos 8, erróneos 2, duplicados 1

| id | Error introducido | Tipo | Resultado esperado |
| --- | --- | --- | --- |
| 1 | — | — | Correcto |
| 2 | Nombre vacío | Nulo | **error**: se descarta |
| 3 | Código INE `3014` (4 dígitos) | Formato | **reparado**: `03014` |
| 4 | Municipio de Madrid (`28079`) | Semántico | **error**: no es de la Comunitat |
| 5 | Coordenadas en el mar | Rango | **aviso**: se descartan las coordenadas |
| 6 | Teléfono `96 123`, email `info@centro,es` | Formato | **aviso** (teléfono) + **reparado** (`info@centro.es`) |
| 1 (repetido) | Mismo `id` que la primera fila | Duplicado | **aviso**: se conserva la primera |
| 7 | Sector `PERSONAS SIN HOGAR` | Valor no contemplado | **aviso**: `INCLUSION_SOCIAL` por defecto |
| 8 | `x_25830`/`y_25830` vacíos | Nulo | **reparado**: coordenadas desde el WKT |
| 9 | Provincia `Castelló` con INE de Valencia | Semántico | **aviso**: manda el código INE |
| 10 | `zero@gva.es` | Valor de relleno | **aviso**: email descartado |

### `cat_errores.xml` → total 9, correctos 6, erróneos 2, duplicados 1

Cada `<entitat>` lleva un comentario con su error.

| Registro | Error introducido | Resultado esperado |
| --- | --- | --- |
| 9001 | Defectos típicos de la fuente: textos sin espacios, email y web sin puntos | **reparado** (municipio, email, web) + **aviso** (nombre y dirección, heurística) |
| 9002 | Sin nombre | **error** |
| — | Sin `n_mero_registre` | **error**: no se puede identificar |
| 9003 | CP `8192` | **reparado**: `08192` |
| 9004 | CP `00800` (Vilanova i la Geltrú) | **reparado**: `08800` |
| 9005 | CP `28003` (Madrid) | **aviso**: sede fuera de Catalunya |
| 9.001 | Igual a 9001 con punto de millares | **aviso** duplicado |
| 9006 | Teléfono `93 123`, dos móviles en un campo | **aviso** + los dos móviles separados |
| 9007 | Municipio inexistente | **aviso**: no está en la tabla INE |

### `can_errores.json` → total 10, correctos 8, erróneos 1, duplicados 1

| numero_registro | Error introducido | Resultado esperado |
| --- | --- | --- |
| ERE2099CA00001 | `wwwadepsi.org` | **reparado**: `https://www.adepsi.org` |
| ERE2099CA00002 | Denominación `_U` | **error** |
| ERE2099CA00003 (×2) | Misma entidad en dos subáreas | **aviso**: se fusionan; descripción con las dos subáreas |
| ERE2099CA00004 | Provincia y municipio `_U` | **reparado**: provincia 38 (prefijo del código). **aviso**: el municipio no se puede deducir, porque el código de la fuente no es el INE |
| ERE2099CA00005 | Municipio 38038 en la provincia 35 | **aviso** semántico |
| ERE2099CA00006 | Área `99` | **aviso**: voluntariado por defecto |
| ERE2099CA00007 | Área "Varios" sin subárea | **aviso** |
| ERE2099CA00008 | Teléfono `(34)12345` | **aviso**: teléfono descartado |
| ERE2099CA00009 | `Avda` + `Avenida Mesa Y Lopez 10` + `10` | **reparado**: `Avenida Mesa Y Lopez, 10` |

## Preguntas probables

**¿Qué hacen los wrappers?**
Son servicios REST, uno por fuente, con su «API de búsqueda»: leen el JSON, el XML o el CSV y lo sirven como JSON sin interpretar valores (transformación sintáctica). El extractor recibe ese JSON y aplica el mapping (transformación semántica), y pide las coordenadas al conversor por HTTP. Se arrancan con `python -m app.lanzador` y cada uno tiene su `/docs`.

**¿Por qué la carga de Canarias casi no hace nada?**
Porque la fuente ya es JSON. Solo comprueba que es una lista de objetos, para que el error sea claro antes de procesar.

**¿Cómo mapeáis "Varios" en Canarias?**
Por `subarea_id`: por ejemplo, D (Migración) va a MIGRACION y E (culturales) a CULTURA. Se usan los códigos y no los nombres porque son más estables. Ver la hoja `mapping_CAN.docx`.

**¿Cómo sacáis el ámbito de Catalunya si el origen no lo tiene?**
Con IA (`infraestructura/clasificador_ambito.py`): por lotes, a partir del nombre, la naturaleza jurídica y la web, y la respuesta solo puede ser uno de los 12 ámbitos. Se guarda en `data/cache/ambitos.json`, así que la recarga da siempre lo mismo y no llama a la IA. Sin clave o sin red se asigna `VOLUNTARIADO_Y_PARTICIPACION_COMUNITARIA` con aviso.

**¿De dónde salen `cod_entidad` y los códigos de localidad y provincia?**
Los genera el almacén (enteros autoincrementales) en las tres fuentes. La entidad se reconoce al recargar por `(fuente, source_id)`, la localidad por `(nombre, provincia)` y la provincia por su nombre. Por eso los códigos no cambian al recargar y una misma localidad que llega desde dos fuentes es una sola fila. Lo comprueban `test_codigos_estables_al_recargar` y `test_misma_provincia_desde_dos_fuentes_es_una_sola`.

**¿Por qué no usáis el código de municipio de Canarias?**
Porque no es el código INE: es una numeración propia (35001 es Las Palmas de Gran Canaria; en el INE, 35001 es Agaete). Lo comprobamos cruzando los 802 registros con la tabla del INE y no coincidía ninguno. Solo usamos su prefijo, que sí es la provincia.

**¿Qué pasa si cargo dos veces el mismo fichero?**
Nada nuevo: el loader hace *upsert* por `(fuente, source_id)`. Lo comprueba `test_recargar_no_duplica`.

**¿Y si dos filas tienen el mismo número de registro?**
En Canarias es la misma entidad inscrita en varias subáreas: se fusionan y se avisa. En las otras fuentes se conserva la primera y se avisa. Siempre cuentan en `duplicados`.

**¿Cómo distinguís un error de un reparado y de un aviso?**
Error: el registro no se puede usar y se descarta. Reparado: había un valor mal y se ha corregido. Aviso: falta algo o es sospechoso, pero se guarda. Añadir `https://` a una URL no es reparar, es normalizar.

**¿Por qué el nombre de Catalunya es aviso y no reparado?**
La separación de palabras es heurística y falla con las preposiciones ("Solidàriadel Vallès"). Llamarlo reparado sería afirmar algo que no es seguro. El municipio sí es reparado, porque se valida contra la tabla oficial del INE.

**¿Cómo convertís las coordenadas de CV?**
Vienen en UTM ETRS89 huso 30 (EPSG:25830). Con `pyproj` se pasan a WGS84 (EPSG:4326). Si faltan, se toman del WKT, y se valida que caen dentro de la Comunitat.

**¿Y las de Canarias y Catalunya?**
Con Selenium sobre el visor de CartoCiudad (`backend/app/servicios/conversor/geocodificador.py`): primero la dirección y, si no se encuentra, el municipio (aviso de coordenada aproximada). Se descartan los resultados de otra provincia o de otro municipio. Las respuestas se guardan en `data/cache/geocode_web.json`, así que la recarga no abre el navegador ni necesita red.

**¿De dónde sale el CP de CV si el origen no lo tiene?**
De la geocodificación inversa de sus coordenadas. Se descarta si el CP es de otra provincia.

**¿Cómo sabéis que funciona?**
`python -m pytest -v`: 118 tests con registros reales y registros rotos a propósito, sin red.
