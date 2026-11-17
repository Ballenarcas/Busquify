# Guion de la demo: Entregable 1

Duración orientativa: 15 minutos y preguntas. **Cada persona explica su parte sin leer el código.**

## Antes de empezar

1. Rellenar "Equipo de prácticas" en las tres hojas de `docs/mappings/`.
2. Tener abiertos el terminal en `backend/`, VS Code con el proyecto, Swagger (`/docs`) y las hojas de mapping.
3. Comprobar que la caché de geocodificación está subida (`data/cache/geocode.json`): sin ella la primera carga tarda una hora.
4. Arrancar desde cero:

```powershell
cd backend
python -m app.cli reiniciar
uvicorn app.main:app --reload
```

## Reparto

| Persona | Parte | Qué enseña | Ficheros |
| --- | --- | --- | --- |
| 1 | Esquemas y arquitectura | Esquemas inferidos; el extractor carga directamente cada fichero (`cargar`) sin limpiar valores (`_U` pasa tal cual) | `docs/esquemas/`, `extractors/base.py` |
| 2 | Comunitat Valenciana | Hoja de mapping CV; ámbito por sector y excepciones por tipo de centro; conversión UTM → WGS84; CP por geocodificación inversa | `mapping_CV.docx`, `extractors/valenciana.py` |
| 3 | Catalunya | Hoja de mapping CAT; textos sin espacios; municipios con la tabla del INE; email y web sin puntos; CP `00800` | `mapping_CAT.docx`, `extractors/catalunya.py` |
| 4 | Canarias | Hoja de mapping CAN; ámbito por área y subárea; fusión de duplicados; direcciones repetidas; provincia `_U` | `mapping_CAN.docx`, `extractors/canarias.py` |
| 5 | Calidad, geocodificación y tests | Severidades e informe que cuadra; geocodificador con caché y descarte de falsos positivos; `python -m pytest -v` | `extractors/comun.py`, `geo/geocoder.py`, `tests/` |

## Desarrollo

1. **Arquitectura (persona 1, 1 min).** Diagrama de `docs/arquitectura.md`: cada extractor carga su fichero (`cargar`) y aplica su mapping (`extraer`); no hay wrappers.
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

**¿Por qué no tenéis wrappers?**
El profesor nos indicó que no hacían falta: basta con que el extractor cargue el fichero. Dentro del extractor separamos igualmente `cargar` (lee el fichero y conserva campos y valores) de `extraer` (aplica el mapping, decide que `_U` es nulo, valida y repara).

**¿Por qué la carga de Canarias casi no hace nada?**
Porque la fuente ya es JSON. Solo comprueba que es una lista de objetos, para que el error sea claro antes de procesar.

**¿Cómo mapeáis "Varios" en Canarias?**
Por `subarea_id`: por ejemplo, D (Migración) va a MIGRACION y E (culturales) a CULTURA. Se usan los códigos y no los nombres porque son más estables. Ver la hoja `mapping_CAN.docx`.

**¿Por qué Catalunya tiene un ámbito constante?**
El origen no clasifica las entidades por colectivo. Todas son ONGD y Canarias clasifica la cooperación internacional como voluntariado: así las dos fuentes son coherentes.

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
Con Nominatim: primero la dirección y, si no se encuentra, el municipio (aviso de coordenada aproximada). Se descartan los resultados de otra provincia o de otro municipio. Las respuestas se guardan en `data/cache/geocode.json`, así que respetamos el límite de 1 petición por segundo y la recarga no necesita red.

**¿De dónde sale el CP de CV si el origen no lo tiene?**
De la geocodificación inversa de sus coordenadas. Se descarta si el CP es de otra provincia.

**¿Cómo sabéis que funciona?**
`python -m pytest -v`: 89 tests con registros reales y registros rotos a propósito, sin red.
