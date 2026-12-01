# Busquify: explicación general

Este documento cuenta **qué hemos construido, por qué y cómo encaja todo**, sin entrar archivo por archivo. Para el detalle de cada fichero, ver [archivos.md](archivos.md).

---

## 1. El problema

Tres administraciones publican registros de entidades del Tercer Sector, cada una a su manera:

| Fuente | Dataset | Formato | Registros |
| --- | --- | --- | --- |
| Canarias | Registro Regional de Entidades Colaboradoras en la prestación de servicios sociales | JSON | 810 |
| Catalunya | Registre d'organitzacions no governamentals per al desenvolupament (ONGD) | XML | 765 |
| Comunitat Valenciana | Centros inclusivos | CSV | 1.697 |

Cada una usa nombres de campo, codificaciones y convenciones distintas, y todas traen errores. El objetivo es un **buscador con apariencia de recurso único**: el usuario busca por nombre, localidad, ámbito o en un mapa sin saber de qué fuente viene cada entidad. Para eso se integran las tres fuentes en un **almacén de datos propio** con un **esquema global** común, y las búsquedas se hacen contra ese almacén.

Este primer entregable cubre la parte de **integración**: esquemas de las fuentes, mappings y extractores (que cargan directamente los ficheros).

---

## 2. Cómo son las fuentes (y qué problemas traen)

Los esquemas de cada fuente los hemos **inferido** de los ficheros reales: `docs/esquemas/` (XSD para el XML, JSON Schema para el JSON y una tabla de columnas para el CSV). Lo más relevante:

| Fuente | Peculiaridades | Errores encontrados |
| --- | --- | --- |
| **Canarias** | `_U` significa "desconocido". Ámbito por área y subárea con códigos. Dirección en cuatro campos. | 49 números de registro repetidos (la misma entidad inscrita en varias subáreas). Tipo de vía y número repetidos dentro del nombre de la vía. Webs sin punto tras `www`. 8 provincias `_U`. 31 entidades con sede fuera de Canarias. **El código de municipio no es el del INE.** |
| **Catalunya** | Elementos vacíos como `<web/>`. Sin coordenadas ni ámbito. | **Los textos han perdido los espacios** ("SantCugatdelVallès") y **los emails y webs han perdido los puntos** ("gmailcom", "http://wwwigmancat"). Varios teléfonos en un campo. CP `00800` (inexistente) y `28003` (Madrid). |
| **C. Valenciana** | Coordenadas UTM (EPSG:25830). Código INE de municipio. Sin CP. | `zero@gva.es` como email de relleno en 413 centros. 84 teléfonos inválidos. Emails con coma (`hotmail,com`). Centros cuyo tipo contradice su sector. |

---

## 3. El esquema global

Es el diagrama UML del enunciado:

```
  Entidad  ──en_localidad (*→1)──►  Localidad  ──en_provincia (1..*→1)──►  Provincia
  cod_entidad, nombre, ambito,      codigo, nombre                        codigo, nombre
  dirección, código_postal,
  longitud, latitud, descripción,
  contacto, URL
```

`ambito` es una enumeración de 12 valores: MAYORES, DISCAPACIDAD, SALUD_MENTAL, INFANCIA_Y_JUVENTUD, MUJER, MIGRACION, INCLUSION_SOCIAL, EDUCACION_Y_FORMACION, EMPLEO_E_INSERCION_LABORAL, SALUD_Y_ATENCION_SOCIOSANITARIA, VOLUNTARIADO_Y_PARTICIPACION_COMUNITARIA y CULTURA_Y_DESARROLLO_COMUNITARIO.

Decisiones sobre el almacén:

- **Los tres códigos los genera el almacén** (enteros autoincrementales). Los identificadores de las fuentes no sirven como códigos globales: son de sistemas distintos, se repiten o, como en Canarias, ni siquiera son lo que parecen.
- **Cada cosa se reconoce por su identidad natural:**
  - la entidad, por `(fuente, source_id)`, es decir, la fuente más su identificador en el origen;
  - la localidad, por `(nombre, provincia)`;
  - la provincia, por su nombre.
- Gracias a eso, recargar un fichero **actualiza** sin duplicar y no cambia los códigos, y una localidad que llega desde dos fuentes es **una sola fila**: Madrid aparece en Canarias y en Catalunya, y en el almacén es una localidad y una provincia.
- Cada entidad guarda además `fuente`, `source_id` y el registro original (`datos_origen`) para **trazabilidad**.

---

## 4. La arquitectura: el extractor

```
 fichero ──► EXTRACTOR ─────────────────────────────► entidad global ──► LOADER ──► almacén ──► API ──► web
             cargar(): fichero -> list[dict]                               códigos
             extraer(): mapping + validación + reparación                  autogenerados
```

Cada fuente tiene un **wrapper** (servicio REST) que lee su fichero y lo sirve como JSON, y un **extractor** que aplica el mapping. Son dos pasos bien separados:

| | Wrapper (`GET /registros`) | Extractor (`extraer(registro)`) |
| --- | --- | --- |
| Qué hace | Lee el fichero. | Interpreta el significado y aplica el mapping. |
| Entrada | El fichero (CSV, XML o JSON). | Un diccionario del JSON que sirve el wrapper. |
| Salida | `list[dict]` con **los mismos campos y valores** del origen. | Entidad del esquema global e incidencias. |
| ¿Sabe qué es `_U`? | No: lo pasa tal cual. | Sí: es "sin dato". |
| ¿Conoce el esquema global? | No. | Sí: contiene el mapping de su fuente. |

Hay un extractor por fuente (`aplicacion/extractores/`). Como `cargar` devuelve siempre una lista de diccionarios, el resto del proceso es igual venga el dato de un CSV, un XML o un JSON.

El **pipeline** (`backend/app/aplicacion/cargar.py`) orquesta: `cargar` → detección de duplicados → `extraer` registro a registro → loader, y cuenta los resultados.

---

## 5. El viaje de un registro, de principio a fin

Seguimos un registro real de Catalunya, el número **540**.

### 5.1 En el fichero XML

```xml
<entitat>
    <n_mero_registre>540</n_mero_registre>
    <nom_de_l_entitat>AssociacióLIVEMÈDIAperalesArtsiCulturesenXarxa</nom_de_l_entitat>
    <naturalesa>Associació</naturalesa>
    <cif_entitat>G64210768</cif_entitat>
    <adre_a>CentreNeàpolisRambladel'Exposició61-69</adre_a>
    <codi_postal>00800</codi_postal>
    <municipi>VilanovailaGeltrú</municipi>
    <tel_fon>938101381</tel_fon>
    <tel_fon_m_bil>660392180</tel_fon_m_bil>
    <correu_electr_nic>info@lab-livemedianet</correu_electr_nic>
    <web>http://wwwlab-livemedianet</web>
</entitat>
```

### 5.2 El extractor de Catalunya carga el XML

El Wrapper_CAT (`leer_catalunya`) convierte el `<entitat>` en un diccionario **sin tocar los valores**:

```json
{"n_mero_registre": "540", "nom_de_l_entitat": "AssociacióLIVEMÈDIAperalesArtsiCulturesenXarxa",
 "codi_postal": "00800", "municipi": "VilanovailaGeltrú", "correu_electr_nic": "info@lab-livemedianet",
 "web": "http://wwwlab-livemedianet", "...": "..."}
```

### 5.3 Pipeline: duplicados

La clave del registro es `540`. No hay otro con la misma clave, así que pasa al extractor.

### 5.4 Extractor de Catalunya: mapping, validación y reparación

| Atributo global | Qué hace el extractor | Resultado | Incidencia |
| --- | --- | --- | --- |
| E.nombre | No tiene espacios: separación heurística | `Associació LIVEMÈDIAperales Artsi Culturesen Xarxa` | **aviso** (heurística, revisar) |
| E.ambito | Elegido por IA para Catalunya | Uno de los 12 ámbitos (por defecto `VOLUNTARIADO_Y_PARTICIPACION_COMUNITARIA`) | — |
| E.dirección | Separación heurística | `Centre Neàpolis Rambladel'Exposició 61-69` | **aviso** |
| L.nombre | Busca "VilanovailaGeltrú" en la tabla del INE sin espacios ni tildes | `Vilanova i la Geltrú` (INE 08307) | **reparado** |
| E.código_postal | `00800`: la provincia "00" no existe → se usa la del municipio (08) | `08800` | **reparado** |
| P.nombre | Prefijo del CP → tabla de provincias del INE | `Barcelona` | — |
| E.descripción | `naturalesa` | `Associació` | — |
| E.contacto | Teléfonos validados + email con el punto restaurado | `938101381 / 660392180 / info@lab-livemedia.net` | **reparado** (email) |
| E.URL | Punto del TLD y de `www.` restaurados | `http://www.lab-livemedia.net` | **reparado** |
| E.latitud/longitud | Geocodificación: la dirección no se encuentra → centro del municipio | `41.2242, 1.7256` | **aviso** (aproximada) |

### 5.5 Pipeline: recuento

Hay incidencias `reparado` y ninguna `error` → cuenta como **correcto** y **reparado**.

### 5.6 Loader: almacén y códigos autogenerados

- Busca la provincia "Barcelona" → ya existe con **código 13** (los códigos dependen del orden de carga).
- Busca la localidad ("Vilanova i la Geltrú", 13) → **código 163**.
- Busca la entidad por `("catalunya", "540")` → no existe → se crea y la base de datos le asigna **`cod_entidad` 1089**.

Si mañana se recarga el fichero, se encuentra la misma entidad por `("catalunya", "540")`, se actualiza y **mantiene el código 1089**.

### 5.7 API y web

`GET /api/search?localidad=Vilanova` la devuelve, con `localidad_nombre` y `provincia_nombre` obtenidos navegando Entidad → Localidad → Provincia, y el mapa la pinta en Vilanova i la Geltrú.

### Dos casos más, en corto

- **Canarias `ERE2021TF00082`.** Aparece **dos veces** en el JSON, una por subárea ("Protección del medio ambiente" y "Cooperación y solidaridad internacional"). En `preparar()` se **fusionan** en una sola entidad. Se deja un aviso de duplicado y la descripción reúne las dos subáreas. El informe lo cuenta en `duplicados`, y por eso de 810 filas salen 749 entidades.
- **Valencia `id=1`.** Las coordenadas `698055, 4211247` en UTM huso 30 se convierten con `pyproj` a `38.0273, -0.7435` (Los Montesinos). El CP `03187` se obtiene por geocodificación inversa. El email `zero@gva.es` se descarta por ser de relleno (aviso). Es un "Centro social" de población general, así que su ámbito es `CULTURA_Y_DESARROLLO_COMUNITARIO`.

---

## 6. Calidad de datos: errores, reparaciones y avisos

El enunciado avisa de que los datasets de evaluación traerán todo tipo de errores y pide **informar de los erróneos** y **reparar e informar de los reparados**. Cada cosa que hace un extractor deja una **incidencia** con una de tres severidades:

| Severidad | Cuándo | Qué pasa con el registro |
| --- | --- | --- |
| **error** | No se puede usar: sin nombre, sin identificador, de otra comunidad. | Se **descarta**. |
| **reparado** | Un valor estaba mal y se ha **corregido** con seguridad. | Se guarda. |
| **aviso** | Falta algo o es sospechoso, pero es usable; o la corrección es solo heurística. | Se guarda. |

Dos criterios que conviene saber explicar:
- **Normalizar no es reparar.** Añadir `https://` a `www.anar.org` o quitar `(34)` a un teléfono es dar formato, no corregir un error, y no deja incidencia.
- **Solo es "reparado" lo que es seguro.** Restaurar "Vilanova i la Geltrú" contra la tabla oficial del INE es seguro. Separar "SolidàriadelVallès" a ojo no lo es, así que queda como aviso.

Los tipos de error del enunciado, con ejemplos reales:

| Tipo | Ejemplo | Tratamiento |
| --- | --- | --- |
| Formato | CP `8192`, `hotmail,com`, teléfono `(34)63979131` | Reparado (`08192`, `hotmail.com`) o descartado con aviso |
| Valores nulos | Nombre vacío; `_U`; sin coordenadas en CV pero con WKT | Error; nulo; reparado desde el WKT |
| Fuera de rango | Coordenadas fuera de la Comunitat | Aviso y coordenadas descartadas |
| Duplicados | `numero_registro` repetido en Canarias | Fusión y aviso |
| Semánticos | CP `00800`; municipio de Madrid en el CSV de Valencia; tipo de centro que contradice el sector | Reparado; error; aviso |

El **informe de cada carga** siempre cuadra: `total = correctos + erróneos + duplicados`. Se guarda en el historial (`GET /api/load/runs`).

Resultado con los datasets reales:

| Fuente | Total | Correctos | Reparados | Erróneos | Duplicados |
| --- | --- | --- | --- | --- | --- |
| Canarias | 810 | 749 | 94 | 0 | 61 |
| Catalunya | 765 | 765 | 735 | 0 | 0 |
| C. Valenciana | 1.697 | 1.697 | 1 | 0 | 0 |

Hay 0 erróneos porque estos datasets no traen registros irrecuperables. Los ficheros de `data/pruebas/` demuestran que, cuando los hay, se detectan.

---

## 7. Tablas de referencia externas

Hay errores que no se pueden reparar con los datos de la propia fuente. Para eso usamos fuentes oficiales:

- **Provincias del INE** (en el código): el nombre de la provincia sale siempre de aquí, así que "Cadiz" (Canarias, sin tilde) y cualquier otra grafía acaban como "Cádiz".
- **Municipios del INE a 1-1-2026** (`data/ref/municipios.csv`), que sirve para:
  - restaurar los municipios de Catalunya (123 reparados);
  - dar el nombre oficial en Valencia (por código INE) y en Canarias (por nombre);
  - deducir la provincia del CP `00800`.

Al cruzar las fuentes con esta tabla descubrimos que **el código de municipio de Canarias no es el del INE**: el 35001 es Las Palmas de Gran Canaria en el dataset, y Agaete en el INE. No coincidía ninguno de los 802 registros. Por eso en Canarias el municipio se busca por nombre y solo se usa el prefijo del código, que sí indica la provincia.

---

## 8. Coordenadas

El mapa necesita latitud y longitud, y cada fuente es distinta:

| Fuente | Origen de las coordenadas | Resultado |
| --- | --- | --- |
| C. Valenciana | UTM ETRS89 huso 30 (EPSG:25830) → WGS84 (EPSG:4326) con `pyproj`, validando que caen dentro de la Comunitat | 100 % |
| Canarias | Geocodificación de la dirección con Selenium sobre el visor de CartoCiudad | Ver el informe de la carga |
| Catalunya | Igual. Muchas son aproximadas (centro del municipio), porque las direcciones llegan sin espacios | Ver el informe de la carga |

Cómo funciona el geocodificador:

1. Busca la **dirección** (calle + número + municipio + CP).
2. Si no la encuentra, busca el **municipio** y lo marca como aproximado (aviso).
3. **Rechaza los falsos positivos**: un resultado cuyo CP es de otra provincia, o una calle con el mismo nombre encontrada en **otro municipio** ("Fonollar 14, Barcelona" encontrada en Badalona).
4. Usa **Selenium** para manejar el visor de CartoCiudad (y gps-coordinates.net para el CP a partir de coordenadas) como lo haría una persona, con una pausa entre búsquedas, y **guarda cada respuesta en una caché** (`data/cache/geocode_web.json`). La primera carga completa tarda horas; con la caché versionada, las siguientes no abren el navegador.

El **código postal** que falta se obtiene del mismo servicio: de la dirección encontrada en Canarias y por geocodificación inversa de las coordenadas en Valencia.

---

## 9. Cómo sabemos que funciona

- **118 tests automáticos** (`python -m pytest -v`), sin red, que usan:
  - registros **reales** de cada fuente, elegidos porque cada uno tiene un problema concreto;
  - registros rotos añadidos a propósito.
- Los tests comprueban el mapping de cada atributo, el ámbito valor por valor, cada reparación, que el informe cuadra, que recargar no duplica ni cambia los códigos, y que el geocodificador descarta los falsos positivos.
- **Esquemas validados**: el XSD y el JSON Schema validan los ficheros reales sin errores.
- **Ficheros de errores** (`data/pruebas/`) para enseñar en directo cada tipo de error y su tratamiento.

---

## 10. Limitaciones conocidas

Conviene decirlas antes de que las pregunten:

- Los **nombres y direcciones de Catalunya** solo se separan de forma heurística ("Solidàriadel Vallès"), y por eso quedan como aviso.
- Unas **630 coordenadas de CAN y CAT son aproximadas** (centro del municipio) y 16 de Canarias no se han podido situar.
- **8 entidades de Canarias** tienen el municipio `_U`. Como su código no es el del INE, no se puede deducir, así que se quedan sin localidad (y, por tanto, sin provincia en el almacén).
- El **ámbito de Catalunya** lo elige una IA a partir del nombre: puede equivocarse, y sin IA se usa el valor por defecto.
- **2 municipios catalanes** ("BiguesiRiells", que se renombró en 2022) no están en la tabla del INE vigente.

---

## 11. Cómo se ejecuta

```powershell
pip install -r backend\requirements.txt
cd backend
python -m app.cli reiniciar                                          # vacía y carga las tres fuentes
python -m app.cli cargar catalunya ..\data\pruebas\cat_errores.xml     # informe detallado de un fichero
python -m app.lanzador                                               # servicios + web en http://127.0.0.1:8000
cd ..
python -m pytest -v                                                  # tests
```

---

## 12. Glosario

| Término | Significado en este proyecto |
| --- | --- |
| **Esquema global** | El modelo común Entidad–Localidad–Provincia al que se llevan las tres fuentes. |
| **Esquema de la fuente** | Estructura de cada dataset, inferida de los ficheros (`docs/esquemas/`). |
| **Mapping** | La correspondencia atributo global ↔ campo(s) de origen + transformación (`docs/mappings/`). |
| **Extractor** | Componente que carga el fichero de una fuente (`cargar`) y aplica su mapping, valida, repara e informa (`extraer`). |
| **Clave de carga / `source_id`** | Identificador del registro en su fuente. Sirve para reconocerlo al recargar. |
| **Código autogenerado** | Identificador que asigna el almacén (`cod_entidad`, código de localidad y de provincia). |
| **Upsert** | Insertar si no existe y actualizar si ya existe. |
| **Incidencia** | Anotación de un registro con severidad error, reparado o aviso. |
| **Geocodificación (inversa)** | Pasar de dirección a coordenadas (de coordenadas a dirección o CP). |
| **UTM / WGS84** | Sistemas de coordenadas: proyectado en metros (el del CSV) / latitud-longitud (el del mapa). |
