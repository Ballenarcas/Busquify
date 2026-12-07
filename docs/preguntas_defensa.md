# Preguntas para la defensa de Busquify (100)

Formato de cada pregunta: **Respuesta** (qué hace el sistema), **Por qué** (justificación) y **Decisión** (la decisión de diseño que se tomó). Las respuestas están sacadas del código actual de `backend/app`.

> **Antes de la defensa, revisad estos puntos.** El código no coincide con lo que se decidió al principio, y es fácil que el profesor lo pregunte:
>
> 1. **Ámbito de Catalunya.** El código (`aplicacion/extractores/catalunya.py`, `AMBITO`) y `docs/esquema-global.md` asignan `VOLUNTARIADO_Y_PARTICIPACION_COMUNITARIA`. La decisión inicial era `CULTURA_Y_DESARROLLO_COMUNITARIO`. Elegid uno y dejad igual el código, el mapping_CAT y la documentación.
> 2. **Wrappers y conversor.** Se han implementado como servicios REST, siguiendo el diagrama de arquitectura del enunciado. Ver la respuesta 12.
> 3. **Conversor UTM.** El conversor de coordenadas (servicio HTTP) usa `pyproj` (`backend/app/servicios/conversor/utm.py`). No es una implementación propia de las fórmulas. Si se acordó hacerlo vosotros, preparad la respuesta 62.

---

## 1. Arquitectura general (9)

### 1. ¿Cuál es la arquitectura del sistema?
- **Respuesta:** Es un integrador ETL que sigue el diagrama del enunciado. Cada fuente (CV en CSV, CAN en JSON, CAT en XML) tiene un extractor, que carga el fichero (`cargar`) y aplica el mapping al esquema global, valida, repara y geocodifica (`extraer`). Un loader hace *upsert* en un almacén SQLite (entidades, localidades, provincias y cargas). Encima hay una API FastAPI de búsqueda y carga y un frontend con mapa OpenLayers.
- **Por qué:** Dentro de cada extractor se separa la lectura del fichero (`cargar`) de la interpretación (`extraer`). Además, el usuario ve un único recurso aunque los datos vengan de tres administraciones.
- **Decisión:** Hacer un warehouse materializado (los datos se copian al almacén) en lugar de un mediador que consulte las fuentes en cada búsqueda.

### 2. ¿Por qué un almacén y no consultar las fuentes en tiempo real?
- **Respuesta:** Los datos se transforman y se guardan una vez, en la carga. Las búsquedas leen solo el almacén.
- **Por qué:** Las fuentes son ficheros estáticos, sin API de consulta. La geocodificación es lenta (varios segundos por búsqueda con Selenium), así que no se puede hacer en cada búsqueda. Y la búsqueda unificada por localidad, provincia o ámbito necesita los datos ya homogéneos.
- **Decisión:** Hacer la geocodificación en la carga, no al consultar (`docs/arquitectura.md`).

### 3. ¿Qué tecnologías habéis usado y por qué?
- **Respuesta:** Python 3.11, FastAPI, SQLAlchemy 2, Pydantic, SQLite, httpx, pyproj y pytest. El frontend es HTML, CSS y JS sin build, con OpenLayers.
- **Por qué:** Python tiene muy buen soporte para CSV, XML y JSON en la librería estándar. FastAPI genera Swagger automáticamente (`/docs`). SQLite no necesita servidor, lo que facilita la demo.
- **Decisión:** Stack ligero: `python -m app.lanzador` arranca siete procesos: web, API de búsqueda, API de carga, tres wrappers y conversor.

### 4. ¿Cuál es el flujo completo de una carga?
- **Respuesta:** El caso de uso `cargar_fuente` (en `backend/app/aplicacion/cargar.py`) sigue estos pasos: (1) el almacén crea un registro en `cargas` con estado `en_curso`; (2) el wrapper de la fuente sirve los registros por HTTP como lista de diccionarios; (3) `extractor.preparar` detecta duplicados; (4) `extractor.extraer` procesa cada registro; (5) el almacén guarda cada entidad dentro de un savepoint; (6) se guardan los totales y las incidencias. Solo usa puertos: no sabe de HTTP ni de SQLAlchemy.
- **Por qué:** Cada paso tiene una sola responsabilidad y deja traza en el informe.
- **Decisión:** Un pipeline común para las tres fuentes. Lo único que cambia por fuente es el extractor.

### 5. ¿Qué diferencia hay entre `cargar` y `extraer`?
- **Respuesta:** `cargar` convierte CSV, XML o JSON en una lista de diccionarios sin interpretar los valores (`_U`, `zero@gva.es` o los textos sin espacios pasan tal cual). `extraer` es semántico: decide qué significa cada valor y lo mapea al esquema global. La lectura la hace el wrapper de la fuente y el mapping, su extractor.
- **Por qué:** Decidir que `_U` significa "sin dato" ya es interpretar, así que le toca a `extraer`. Leer y mapear por separado permite probar cada paso.
- **Decisión:** La frontera está en "no se interpreta ningún valor en `cargar`".

### 6. ¿Por qué un extractor por fuente y no uno genérico configurable?
- **Respuesta:** Hay `valenciana.py`, `canarias.py` y `catalunya.py`, que heredan de `Extractor` (`base.py`), y la lógica compartida está en `dominio/normalizacion.py`.
- **Por qué:** Cada fuente tiene reglas muy distintas: CAN fusiona subáreas, CAT restaura espacios y CV convierte UTM. Un transformador genérico acabaría lleno de casos especiales. Así, cada hoja de mapping (`docs/mappings/mapping_*.docx`) corresponde a un fichero de código.
- **Decisión:** Patrón plantilla. `Extractor` define `cargar`, `clave`, `preparar` y `extraer`, y cada fuente implementa los suyos.

### 7. ¿Cómo añadiríais una cuarta fuente?
- **Respuesta:** Se crea un extractor (una clase con `cargar`, `clave` y `extraer`), se registra en `aplicacion/extractores/__init__.py` y se añade la fuente a `FUENTES_SOPORTADAS`. El almacén, el loader, la API y el frontend no cambian.
- **Por qué:** El esquema global y el pipeline no dependen de la fuente.
- **Decisión:** Hacer el sistema extensible por registro de clases, sin tocar el núcleo.

### 8. ¿Qué pasa si falla un registro? ¿Se para la carga?
- **Respuesta:** No. Un registro irrecuperable se cuenta como erróneo y se sigue con el siguiente. Si falla al guardarse, el `session.begin_nested()` (savepoint) deshace solo ese registro. Solo se para todo si el fichero entero no se puede leer, y entonces la carga queda `fallida`.
- **Por qué:** Un fichero real siempre trae registros malos, y perder 2.000 registros buenos por uno malo no tiene sentido.
- **Decisión:** "El pipeline nunca aborta por un registro": descarta lo irrecuperable, repara lo posible y deja traza de todo.

### 9. ¿Dónde está la configuración?
- **Respuesta:** En `config.py`, con pydantic-settings, que lee `.env`. Las variables son `DATABASE_URL`, `GEOCODIFICACION_ACTIVA`, `GEOCODIFICADOR_NAVEGADOR`, `GEOCODIFICADOR_HEADLESS`, `GEOCACHE_PATH`, `COORDINATES_SERVICE_URL` y `RAW_DATA_DIR`.
- **Por qué:** Así se puede cambiar de base de datos, desactivar la red para los tests o apuntar a otro servidor sin tocar el código.
- **Decisión:** Configuración por variables de entorno (estilo 12-factor), con valores por defecto que funcionan sin `.env`.

## 2. Carga de ficheros en el extractor (7)

### 10. ¿Cómo carga el extractor de la Comunitat Valenciana su fichero?
- **Respuesta:** `ValencianaExtractor.cargar` lee el CSV con `csv.DictReader` en UTF-8 con BOM (`utf-8-sig`) y separador `,`, y devuelve un diccionario por fila. Recorta los espacios de cada celda y convierte las vacías en `None`.
- **Por qué:** El BOM haría que la primera columna se llamara `﻿WKT`. Convertir vacío en `None` es representación, no interpretación.
- **Decisión:** Quitar espacios y vacíos sí entra en `cargar`. Cualquier otra limpieza va a `extraer`.

### 11. ¿Y los de Catalunya y Canarias?
- **Respuesta:** `CatalunyaExtractor.cargar` parsea el XML con `ElementTree` y genera un diccionario por cada `<entitat>`, con las etiquetas hijas como claves. `CanariasExtractor.cargar` lee el JSON y solo comprueba que sea una lista de objetos; si no, lanza un `ValueError`.
- **Por qué:** Las tres devuelven lo mismo (`list[dict]`), así el pipeline trata igual las tres fuentes.
- **Decisión:** Cada wrapper tiene su lector en su propio fichero (`servicios/wrappers/canarias.py`, `catalunya.py`, `valenciana.py`), como si estuviera en otro servidor, y cada extractor implementa `extraer`.

### 12. ¿Cómo son los wrappers?
- **Respuesta:** Tres servicios REST (Wrapper_CAN, Wrapper_CAT y Wrapper_CV, `servicios/wrappers/`), cada uno con su «API de búsqueda» `GET /registros` que sirve en JSON paginado los registros de su fuente. El extractor recibe los registros por HTTP (`infraestructura/http.py`) y, en Canarias y Catalunya (fuentes sin coordenadas), pide las coordenadas al conversor por HTTP. `POST /registros` traduce un fichero enviado, para no compartir disco.
- **Por qué:** Es la arquitectura del enunciado: cada fuente se envuelve en un servicio, así puede cambiar de formato o de ubicación sin tocar el back-end.
- **Decisión:** El wrapper solo lee (transformación sintáctica, sin interpretar valores) y el extractor interpreta (mapping).

### 13. ¿Qué pasa si el fichero está mal formado?
- **Respuesta:** El wrapper no puede leer el fichero (XML roto, JSON que no es lista…) y responde 422. `cargar_fuente` lo captura, la registra como incidencia de error y la carga queda `fallida`. Una fuente que no existe da `ValueError` en `get_extractor`.
- **Por qué:** Un fichero ilegible no tiene registros recuperables. Hay que avisar, no inventar datos.
- **Decisión:** Los errores de formato afectan a todo el fichero. Los errores de datos afectan a un solo registro.

### 14. ¿Qué pasaría con un CSV separado por `;` o en Latin-1?
- **Respuesta:** Con `;`, `DictReader` leería cada fila como una sola columna, faltarían `id` y `nombre`, y todos los registros serían erróneos (la carga queda `fallida`). Con Latin-1, la lectura en UTF-8 lanza un `UnicodeDecodeError` y la carga queda `fallida`.
- **Por qué:** `cargar` espera el formato de la fuente oficial: UTF-8 y `,`.
- **Decisión:** No se intenta adivinar el formato. Como mejora, se podría usar `csv.Sniffer` (ya se usa en la tabla de municipios) y probar `cp1252` si falla UTF-8.

### 15. ¿Por qué `cargar` no limpia `_U` en Canarias?
- **Respuesta:** Porque `_U` es una convención de la fuente que significa "desconocido". La interpretación se hace en `extraer`, a través de `comun.texto`, que tiene `_U` en el conjunto `NULOS`.
- **Por qué:** Es semántica, no sintaxis.
- **Decisión:** Todos los "sin dato" (`_U`, `N/A`, `NULL`, `-`…) se tratan en un único sitio, `NULOS`.

### 16. ¿Cómo probaríais la carga de ficheros de forma aislada?
- **Respuesta:** Con `tests/test_carga_ficheros.py`: llama a `get_extractor(fuente).cargar(...)` y comprueba CSV a diccionarios, vacíos a `None`, XML a diccionarios, CAN tal cual y el rechazo de un JSON que no es lista.
- **Por qué:** Así se ve que la lectura conserva los valores del origen antes de aplicar el mapping.
- **Decisión:** Probar `cargar` por separado de `extraer`, aunque estén en la misma clase.

## 3. Extractor Comunitat Valenciana (8)

### 17. ¿Cómo se identifica cada registro de CV?
- **Respuesta:** Por la columna `id` del CSV, que se guarda como `source_id`. Si falta, el registro es un error y se descarta.
- **Por qué:** Sin una clave estable no se pueden detectar duplicados ni actualizar en una recarga.
- **Decisión:** La clave de carga es `(fuente, source_id)`. El código del almacén (`cod_entidad`) es otro y lo autogenera la base de datos.

### 18. ¿Qué nombre se usa, el del centro o el del titular?
- **Respuesta:** `nombre` (el centro) va a `E.nombre`. El titular (`entidad`) va a la descripción: "tipo_centro. Titular: X".
- **Por qué:** Lo que se busca y se ve en el mapa es el centro, con su dirección. El titular puede tener cientos de centros.
- **Decisión:** E.nombre = nombre del centro, y el titular va en la descripción.

### 19. ¿Cómo se obtienen la localidad y la provincia en CV?
- **Respuesta:** A partir de `cod_ine_mun`. Si tiene menos de 5 dígitos se completa con ceros (reparado). Los dos primeros dígitos son la provincia, que tiene que ser 03, 12 o 46; si no, el registro es un error. El nombre del municipio sale de la tabla del INE (`data/ref/municipios.csv`) y el de la provincia de la tabla `PROVINCIAS`.
- **Por qué:** El código INE es más fiable que el texto libre de la columna `provincia`.
- **Decisión:** Si la columna `provincia` contradice el código INE, prevalece el código y se emite un aviso.

### 20. ¿Cómo se calcula el ámbito en CV?
- **Respuesta:** Por `sector`: MAYORES, DISCAPACIDAD, SALUD_MENTAL, INCLUSION_SOCIAL, MIGRACION, INFANCIA_Y_JUVENTUD o MUJER. Algunos `tipo_centro` lo sobrescriben: taller prelaboral → EMPLEO; centros sociales o clubs de convivencia → CULTURA (solo si el sector es población en general); hogares de mayores → MAYORES; CEEM → SALUD_MENTAL. Un sector desconocido da INCLUSION_SOCIAL con aviso.
- **Por qué:** El tipo de centro es más específico que el sector. "Población en general" sola diría poco.
- **Decisión:** Tabla por sector con excepciones por tipo de centro (mapping_CV).

### 21. ¿Por qué el CV no tiene URL?
- **Respuesta:** El CSV no tiene ninguna columna de web, así que `url=None`.
- **Por qué:** No se inventan datos.
- **Decisión:** Un atributo sin correspondencia en la fuente se queda en nulo, y así consta en el mapping.

### 22. ¿Qué es `zero@gva.es` y qué hacéis con él?
- **Respuesta:** Es un email de relleno que la Generalitat pone cuando no hay email. Se descarta con un aviso (`EMAILS_RELLENO`).
- **Por qué:** Guardarlo haría que cientos de entidades tuvieran el mismo contacto, que es falso.
- **Decisión:** Hay una lista de rellenos por fuente, que se pasa a `comun.email(relleno=...)`.

### 23. ¿De dónde sale el código postal en CV?
- **Respuesta:** El CSV no tiene CP. Si hay coordenadas válidas, se obtiene por geocodificación inversa (búsqueda inversa de gps-coordinates.net, porque el visor de CartoCiudad no la tiene). Si no hay coordenadas, se geocodifica la dirección y se toma el CP del resultado. Un CP que no es de la provincia del registro se descarta.
- **Por qué:** El CP es un campo de búsqueda del esquema global.
- **Decisión:** El CP calculado se marca como aviso, porque no viene del origen, y se valida contra la provincia.

### 24. ¿Qué pasa si las coordenadas de CV son imposibles (p. ej. 9999999)?
- **Respuesta:** Tras convertirlas, si caen fuera de la caja de la Comunitat (lat 37,8–40,8, lon −1,6–0,7) se descartan con un aviso, y se geocodifica la dirección como en CAN y CAT (incidencia "reparado"). Si `x_25830` e `y_25830` están vacías pero hay un `WKT POINT(x y)`, se toman de ahí (reparado).
- **Por qué:** Un punto en el mar o fuera de España es peor que no tener punto, y la dirección permite recuperarlo.
- **Decisión:** Validar las coordenadas por rango geográfico, con la geocodificación como respaldo.

## 4. Extractor Canarias (9)

### 25. ¿Por qué Canarias tiene registros repetidos?
- **Respuesta:** La misma entidad (mismo `numero_registro`) aparece una vez por cada subárea en la que está inscrita.
- **Por qué:** El origen es un registro de inscripciones, no de entidades.
- **Decisión:** `CanariasExtractor.preparar` fusiona las filas en una sola entidad, con un aviso (y avisa también si los nombres no coinciden).

### 26. Si una entidad está en varias áreas, ¿qué ámbito se le pone?
- **Respuesta:** Se calcula el ámbito de cada fila y se elige el primero que no sea VOLUNTARIADO. La descripción junta todas las subáreas, separadas por `;`.
- **Por qué:** VOLUNTARIADO es el valor más genérico, así que se prefiere el más específico. La información del resto no se pierde, porque queda en la descripción.
- **Decisión:** Un único ámbito (el enum es monovaluado) y todas las áreas en la descripción.

### 27. ¿Cómo se mapea el ámbito en Canarias?
- **Respuesta:** Por `area_id`: 01 Menores → INFANCIA_Y_JUVENTUD, 02 → MAYORES, 03 y 07 → DISCAPACIDAD, 04 Drogodependencia → SALUD_Y_ATENCION_SOCIOSANITARIA, 05 → MUJER, 06 → INCLUSION_SOCIAL, 09 → VOLUNTARIADO. El área 08 "Varios" se decide por `subarea_id` (de la A a la I). Si falta `area_id`, se usa `area_nombre`.
- **Por qué:** "Varios" mezcla cosas muy distintas (vecinos, LGTBI, migración, cultura, sindicatos…).
- **Decisión:** Dos tablas, `AMBITO_POR_AREA` y `AMBITO_POR_SUBAREA_08`.

### 28. ¿Es `direccion_municipio_id` el código INE?
- **Respuesta:** No. Es una numeración propia de la fuente (35001 es Las Palmas de Gran Canaria, mientras que en el INE 35001 es Agaete). Tampoco es un CP (La Matanza tiene 38250, pero su CP es 38370). Solo se usa su prefijo para deducir la provincia.
- **Por qué:** Se comprobó contra la tabla del INE y salían municipios equivocados.
- **Decisión:** El municipio se busca por nombre en la tabla del INE, y el código de la fuente nunca se usa como CP.

### 29. ¿Y si la provincia viene como `_U`?
- **Respuesta:** Se deduce del prefijo de `direccion_municipio_id` (reparado). Si tampoco hay municipio, se emite un aviso y la entidad queda sin localidad.
- **Por qué:** El prefijo de 2 dígitos sí coincide con el código de provincia.
- **Decisión:** Se usa una fuente secundaria de información dentro del mismo registro.

### 30. ¿Qué hacéis con entidades de Canarias con sede fuera de Canarias?
- **Respuesta:** Se mantienen con un aviso (p. ej. una entidad con sede en Madrid).
- **Por qué:** Están en el registro canario y prestan servicio allí. Descartarlas supondría perder datos válidos.
- **Decisión:** Un aviso, no un error. En CV, en cambio, un municipio fuera de la Comunitat sí es un error.

### 31. ¿Cómo se compone la dirección en Canarias?
- **Respuesta:** Tipo de vía expandido (`Avda` → Avenida, `Ctra` → Carretera…), más vía, número y complemento. Se quita "C/" del nombre, el tipo de vía repetido ("Avda Avenida…") y el número repetido al final. `s/n` se normaliza.
- **Por qué:** El origen trae la dirección en 4 campos con muchas repeticiones, y una dirección limpia geocodifica mejor.
- **Decisión:** La reparación se informa con el texto original y el resultado.

### 32. ¿De dónde salen las coordenadas y el CP de Canarias?
- **Respuesta:** De la geocodificación con Selenium, a partir de la dirección compuesta y el municipio. El CP solo se toma si se encontró la dirección exacta.
- **Por qué:** El origen no tiene ni coordenadas ni CP.
- **Decisión:** Geocodificación web (decisión del grupo), y el CP del centro de un municipio no se usa.

### 33. ¿Cómo se arregla un nombre de municipio como "Palmas de Gran Canaria (Las)"?
- **Respuesta:** Se busca en la tabla del INE ignorando tildes, espacios y mayúsculas, y si no aparece se reordena el artículo con `reordenar_articulo` → "Las Palmas de Gran Canaria".
- **Por qué:** El formato del INE pone el artículo al final, y así no coincidiría con otras fuentes ni con lo que escribe el usuario.
- **Decisión:** Nombres de localidad en formato natural y comunes a todas las fuentes.

## 5. Extractor Catalunya (7)

### 34. ¿Qué problema tiene el XML de Catalunya?
- **Respuesta:** Muchos textos llegan sin espacios ("AccióSolidàriaIgman"), sin puntos en webs y emails ("wwwisilcat"), sin provincia y sin coordenadas.
- **Por qué:** Es un problema de la exportación de la fuente.
- **Decisión:** Reparar con heurísticas y con tablas de referencia (INE), y marcar como aviso lo que no es seguro.

### 35. ¿Cómo se restauran los espacios?
- **Respuesta:** Con `comun.separar_palabras`, que inserta un espacio en cada cambio de minúscula a mayúscula, tras `,` y `;` y, en direcciones, entre letras y números. Queda marcado como aviso "(revisar)".
- **Por qué:** No hay diccionario de nombres, y la heurística no separa preposiciones en minúscula ("Solidàriadel Vallès").
- **Decisión:** Si la reparación no es exacta, se marca como **aviso** y no como reparado, para no dar por buena una heurística.

### 36. ¿Y el municipio sin espacios?
- **Respuesta:** Se busca en la tabla del INE ignorando espacios, solo en las provincias 08, 17, 25 y 43. Si aparece, se usa el nombre oficial y se marca como reparado (exacto). Si no, se aplica la heurística con aviso.
- **Por qué:** La tabla oficial da una restauración exacta ("SantCugatdelVallès" → "Sant Cugat del Vallès").
- **Decisión:** Tabla oficial antes que heurística.

### 37. ¿Cómo sabéis la provincia en Catalunya si el XML no la trae?
- **Respuesta:** Por el prefijo del CP. Si el CP no es válido, por el prefijo del código INE del municipio encontrado. Si no hay ninguno, se emite un aviso y queda sin provincia.
- **Por qué:** En España, los dos primeros dígitos del CP son la provincia.
- **Decisión:** P.nombre siempre sale de la tabla del INE, para que "Barcelona" se escriba igual en todas las fuentes.

### 38. ¿Qué hacéis con un CP como "00800" o "8001"?
- **Respuesta:** "8001" (4 dígitos) se completa a "08001" (reparado). "00800" tiene un prefijo de provincia inexistente: se corrige con la provincia del municipio → "08800" (reparado), o se descarta si no hay municipio. Un CP de otra provincia catalana distinta a la del municipio da aviso.
- **Por qué:** Excel y otras herramientas quitan el 0 inicial, un error muy típico.
- **Decisión:** Validar el formato en `comun.codigo_postal` y la coherencia geográfica en cada extractor.

### 39. ¿Qué ámbito tienen las ONGD catalanas?
- **Respuesta:** Lo elige una IA (Gemini por defecto, o Claude) entre los 12 ámbitos, a partir del nombre, la naturaleza jurídica y la web (`infraestructura/clasificador_ambito.py`). La respuesta está restringida a esos 12 valores y se comprueba al leerla.
- **Por qué:** El registre d'ONGD no trae ningún campo de sector o área; una constante pondría a todas en el mismo ámbito.
- **Decisión:** IA por lotes con caché (`data/cache/ambitos.json`), para que la recarga sea determinista y no llame a la IA. Sin clave o sin red: `VOLUNTARIADO_Y_PARTICIPACION_COMUNITARIA` con aviso.

### 40. ¿Qué va a la descripción en Catalunya?
- **Respuesta:** `naturalesa` (Associació, Fundació, Delegació…), con los espacios restaurados mediante un diccionario cerrado (`NATURALESA`). Si aparece un valor nuevo, se usa la heurística.
- **Por qué:** Es un dominio cerrado de unos 12 valores, así que se puede reparar de forma exacta.
- **Decisión:** Diccionario para los dominios cerrados y heurística solo para el texto libre.

## 6. Limpieza y reparación (11)

### 41. ¿Qué tipos de incidencia hay?
- **Respuesta:** Hay tres. `error`: el registro se descarta (sin nombre, sin id, de otra comunidad en CV). `reparado`: un valor estaba mal, se corrige y el registro se guarda. `aviso`: falta algo o hay algo sospechoso, pero el registro se guarda.
- **Por qué:** Distinguir lo que se ha corregido con seguridad de lo que es dudoso.
- **Decisión:** Tres severidades, cada una con su efecto en los contadores del informe.

### 42. ¿Cuándo se descarta un registro?
- **Respuesta:** Solo cuando no se puede identificar o no tiene sentido guardarlo: falta el id o el nombre, el código INE es inválido en CV o el municipio está fuera de la Comunitat Valenciana. La falta de dirección, coordenadas o contacto se queda en aviso.
- **Por qué:** Una entidad sin coordenadas sigue siendo útil en la búsqueda por nombre.
- **Decisión:** Ser mínimamente estrictos: descartar solo lo imprescindible.

### 43. ¿Cómo validáis los teléfonos?
- **Respuesta:** Se separan por salto de línea, `/`, `;` o `,`. Se quitan los prefijos `+34`, `0034` y `(34)`. Si hay 18 dígitos seguidos, son dos números. Un número es válido si tiene 9 dígitos y empieza por 6, 7, 8 o 9. Los no válidos se descartan con aviso.
- **Por qué:** Es el formato del plan de numeración español.
- **Decisión:** Los teléfonos se guardan solo como dígitos y sin duplicados.

### 44. ¿Y los teléfonos con extensión?
- **Respuesta:** "932065910 Ext187" y "932065910(187)" se guardan como "932065910", con incidencia reparado.
- **Por qué:** La extensión no es parte del número y haría fallar la validación.
- **Decisión:** Se guarda el número principal, y la incidencia deja constancia del original.

### 45. ¿Qué reparaciones de email hacéis?
- **Respuesta:** Se pasa a minúsculas y sin espacios. Se quitan las notas entre paréntesis ("(personal)"). Se restaura el punto del dominio ("gmailcom" → "gmail.com", "hotmail,com" → "hotmail.com"). Se separan varios emails en un mismo campo. Se descartan los rellenos. Después se valida con una expresión regular.
- **Por qué:** Son los errores reales que aparecen en las tres fuentes.
- **Decisión:** Reparar solo cuando el resultado es inequívoco y, si no, avisar y descartar.

### 46. ¿Cómo sabéis dónde poner el punto en "gmailcom"?
- **Respuesta:** Si el dominio no tiene punto y termina en un TLD conocido (`info`, `com`, `org`, `cat`, `net`, `edu`, `gob`, `coop`, `ong`, `es`, `eu`, `fr`), se inserta el punto antes del TLD.
- **Por qué:** Una lista cerrada de TLD evita cortar mal palabras arbitrarias.
- **Decisión:** Una lista blanca de TLD (`TLDS`), ampliada con `coop`, `ong` y `fr` tras ver casos reales.

### 47. ¿Qué pasa con varios emails pegados, como "a@oliva.esmp@oliva.es"?
- **Respuesta:** Se cortan tras un dominio con punto y un TLD conocido → `a@oliva.es` y `mp@oliva.es`. Se guardan todos, unidos con " / ". Si el dominio no tiene punto ("x@yahooesy@yahoo.es"), no se sabe dónde cortar y se descarta con aviso.
- **Por qué:** No se puede cortar sin un punto de referencia fiable.
- **Decisión:** Guardar todos los emails válidos en lugar de quedarse solo con el primero.

### 48. ¿Cómo se reparan las URL?
- **Respuesta:** Se añade `https://` si falta (normalización, sin incidencia). Se quita el esquema repetido ("http://https://"). Se restauran el punto del TLD y el de "www." (`wwwisilcat` → `www.isil.cat`). Un perfil "@x(Instagram)" se convierte en `https://www.instagram.com/x`. Un host sin punto se descarta.
- **Por qué:** La web es un campo del esquema global y en el mapa tiene que ser un enlace que funcione.
- **Decisión:** Tocar el host es una reparación, mientras que añadir el esquema es solo normalizar.

### 49. ¿Cómo se forma el campo contacto?
- **Respuesta:** Los teléfonos válidos más los emails válidos, sin repeticiones, unidos con " / " (`unir_contacto`).
- **Por qué:** El esquema global solo tiene un atributo `contacto`.
- **Decisión:** Se concatena en un campo en lugar de crear columnas nuevas fuera del esquema.

### 50. ¿Qué valores se consideran "sin dato"?
- **Respuesta:** `""`, `_U`, `N/A`, `NA`, `NULL`, `NONE`, `NAN`, `-` y `--` (`NULOS`), después de recortar y colapsar espacios con `comun.texto`.
- **Por qué:** Cada fuente indica la ausencia de dato a su manera.
- **Decisión:** Un único punto de normalización para los nulos.

### 51. ¿Por qué guardáis `datos_origen`?
- **Respuesta:** Es el registro original en JSON (o las filas fusionadas, en CAN), guardado en `entidades.datos_origen`.
- **Por qué:** Da trazabilidad: si el profesor pregunta "¿de dónde sale esto?", se puede ver el valor original junto al reparado.
- **Decisión:** Linaje del dato dentro del almacén.

## 7. Geocodificación (9)

### 52. ¿Qué servicio de geocodificación usáis?
- **Respuesta:** El visor de CartoCiudad (IGN) manejado con **Selenium** (`ScraperCartoCiudad`, en `backend/app/servicios/conversor/geocodificador.py`): escribe la dirección en el buscador, pulsa el candidato del municipio buscado y lee las coordenadas y el CP del portal de la respuesta interna de la página. Para la inversa (CP de unas coordenadas, en la CV) el visor no sirve y se usa gps-coordinates.net (`ScraperGpsCoordinates`): rellena latitud y longitud y pulsa «Get Address». La validación de los resultados y la caché están en la clase `Geocodificador`, en el mismo fichero.
- **Por qué:** Es la técnica del material de apoyo de la asignatura; CartoCiudad es el callejero oficial, gratuito y sin clave, y da el CP del portal, más fiable que el de las fuentes.
- **Decisión:** Geocodificación web para CAN y CAT (decisión del grupo).

### 53. ¿Cómo funciona el Selenium y cómo evitáis saturar la web?
- **Respuesta:** Se abre un único navegador (Chrome por defecto, o Edge; sin ventana salvo `GEOCODIFICADOR_HEADLESS=false`) y se reutiliza. Para cada búsqueda se escribe la dirección en el buscador del visor, se espera a que la lista de candidatos de la pantalla deje de cambiar, se pulsa el del municipio buscado y se leen las coordenadas del globo que el visor dibuja en el mapa (hasta 15 s). Si es un municipio, se usa la herramienta "Obtener dirección en un punto del mapa" sobre el centro del mapa. El CP, que el visor no muestra, sale de la inversa en gps-coordinates.net. Entre búsquedas hay una pausa de 1 s (con un lock y `time.monotonic`), y cada respuesta se guarda en la caché.
- **Por qué:** La pausa evita saturar una web pública. Leer la respuesta interna da el CP del portal y el municipio sin depender de cómo los pinta la página.
- **Decisión:** Una caché persistente y un único punto de acceso (`get_geocodificador`, singleton con `lru_cache`).

### 54. ¿Cómo funciona la caché?
- **Respuesta:** Es un JSON en `data/cache/geocode_web.json`. La clave es `cartociudad|search|<texto>|<municipio>` o `reverse|<lat>,<lon>`. Se guarda cada 25 consultas nuevas y al final de cada carga, aunque la carga falle, escribiendo primero en `.tmp` y renombrando después. También se cachean las respuestas vacías, pero no los errores de red.
- **Por qué:** Si no, la primera carga completa tarda muchísimo y cada recarga lo repetiría. La caché versionada hace que la demo no dependa de la red.
- **Decisión:** Caché versionada en git y escritura atómica para no corromperla.

### 55. ¿Por qué no se cachean los errores de red?
- **Respuesta:** Si falla el navegador o la red, se devuelve `None` sin guardar nada (y se abre otro navegador en la siguiente búsqueda), y se reintentará en la próxima carga.
- **Por qué:** Un fallo temporal no debe quedar como "esta dirección no existe" para siempre.
- **Decisión:** Distinguir "no encontrado" (se cachea) de "no se pudo preguntar" (no se cachea).

### 56. ¿Qué estrategia de búsqueda seguís?
- **Respuesta:** Primero, "calle (vía y número, sin piso), CP municipio, provincia, España"; solo cuenta como dirección si el resultado trae CP (si la web no encuentra la calle devuelve el municipio sin CP). Si falla, "municipio, provincia, España" con precisión de municipio (aproximada, con aviso). Sin municipio, se busca por CP.
- **Por qué:** La dirección exacta es mejor, y el municipio es un respaldo razonable para que la entidad salga en el mapa.
- **Decisión:** Degradación progresiva de la precisión, indicada en el informe.

### 57. ¿Cómo evitáis colocar una entidad en una calle homónima de otra provincia?
- **Respuesta:** Se descarta un resultado cuyo CP no empiece por el código de la provincia esperada. Y, si la calle aparece en otra "ciudad", se considera un posible falso positivo.
- **Por qué:** "Calle Mayor" existe en cientos de municipios.
- **Decisión:** Validar cada resultado contra la provincia y el municipio conocidos.

### 58. ¿Qué es la tolerancia de 3 km?
- **Respuesta:** Si la calle se encuentra con otro nombre de ciudad (p. ej. "La Cuesta" en vez de "San Cristóbal de La Laguna", o "Lérida" en vez de "Lleida"), se acepta si está a 3 km o menos del centro del municipio (distancia haversine), con un aviso.
- **Por qué:** La web etiqueta muchas calles con el barrio o la entidad de población, no con el municipio. Sin esto se perdían direcciones buenas.
- **Decisión:** `DISTANCIA_MAX_KM = 3.0`, como compromiso entre aceptar barrios y rechazar homónimos.

### 59. ¿Cómo comparáis "La Laguna" con "San Cristóbal de La Laguna"?
- **Respuesta:** Con `_mismo_municipio`: se quitan tildes y signos, se pasa a minúsculas y se comprueba si un nombre contiene al otro, probando cada mitad de los nombres bilingües ("Alicante/Alacant").
- **Por qué:** Los nombres oficiales y los de OSM difieren en artículos, idiomas y forma larga o corta.
- **Decisión:** Comparación tolerante y no igualdad exacta.

### 60. ¿Se puede cargar sin conexión a Internet?
- **Respuesta:** Sí, con `GEOCODIFICACION_ACTIVA=false`: solo se usa la caché. Lo que no está en caché queda sin coordenadas, con aviso.
- **Por qué:** Para los tests y la demo sin red.
- **Decisión:** La red es opcional, y los tests nunca abren el navegador.

## 8. Coordenadas (5)

### 61. ¿En qué sistema vienen las coordenadas de CV?
- **Respuesta:** En UTM ETRS89, huso 30N (EPSG:25830), en metros (`x_25830`, `y_25830`). Se convierten a WGS84 (EPSG:4326), en grados, que es lo que usan el almacén y OpenLayers.
- **Por qué:** El esquema global pide longitud y latitud en grados, y el mapa trabaja en WGS84 y Web Mercator.
- **Decisión:** Guardar todo en WGS84 en el almacén.

### 62. ¿Cómo convertís de UTM a WGS84?
- **Respuesta:** `utm_to_wgs84(x, y, 30)` en `backend/app/servicios/conversor/utm.py`. Usa `pyproj.Transformer.from_crs(25830, 4326, always_xy=True)`, cacheado con `lru_cache`, o un servicio HTTP si se configura `COORDINATES_SERVICE_URL` (recibe `x`, `y` y `zone` y devuelve `latitud` y `longitud`).
- **Por qué:** pyproj es la implementación de referencia de PROJ. La opción HTTP permite tener el conversor como un servicio aparte, como en el diagrama.
- **Decisión:** Hacer el conversor intercambiable. *(Si se exige implementación propia, revisad el punto 3 del inicio: las fórmulas de Coticchia-Surace o Krüger, con a=6378137 y f=1/298.257222101 para GRS80, k0=0,9996, falso Este 500.000 m y meridiano central −3°.)*

### 63. ¿Por qué `always_xy=True`?
- **Respuesta:** Obliga a usar el orden (x, y), es decir, (longitud, latitud), en lugar del orden oficial de EPSG:4326, que es latitud y luego longitud.
- **Por qué:** Es la fuente de error más típica: puntos en el Índico por intercambiar los ejes.
- **Decisión:** Orden explícito y una función que devuelve `(latitud, longitud)` con nombre claro.

### 64. ¿Cómo detectáis coordenadas erróneas?
- **Respuesta:** Si no se pueden convertir (excepción), o si el resultado cae fuera de la caja de la Comunitat Valenciana (`CAJA_CV`), se descartan con aviso y se geocodifica la dirección.
- **Por qué:** Un valor como 9999999 se convierte "bien" en lo matemático, pero da un punto absurdo.
- **Decisión:** Validación geográfica por rango y no solo de formato.

### 65. ¿Qué precisión tienen las coordenadas geocodificadas por municipio?
- **Respuesta:** Son el centro del municipio. Se avisa con "coordenadas aproximadas del municipio" y no se toma el CP de ese resultado.
- **Por qué:** Es mejor un punto aproximado que no aparecer en el mapa, pero el CP del centro puede no ser el de la entidad.
- **Decisión:** Distinguir la precisión `direccion` de la precisión `municipio` en el resultado.

## 9. Almacén y modelo (8)

### 66. ¿Cuál es el modelo del almacén?
- **Respuesta:** Cuatro tablas: `provincias` (codigo, nombre único), `localidades` (codigo, nombre, provincia_codigo, con única la pareja nombre+provincia), `entidades` (cod_entidad, atributos del esquema global, localidad_codigo, fuente, source_id, datos_origen y marcas de tiempo) y `cargas` (historial).
- **Por qué:** Es el diagrama UML del enunciado: Entidad *→1 Localidad *→1 Provincia.
- **Decisión:** Modelo normalizado, donde la provincia de una entidad se obtiene a través de su localidad.

### 67. ¿Cómo se generan los códigos de entidad, localidad y provincia?
- **Respuesta:** Los autogenera la base de datos (enteros autoincrementales). Los códigos de las fuentes no se usan como códigos del almacén.
- **Por qué:** Las fuentes usan sistemas incompatibles: el `id` de CV, el `numero_registro` de CAN, el número de registre de CAT, o la numeración propia de municipios de CAN, que no es la del INE. Mezclarlos daría colisiones.
- **Decisión:** Claves sustitutas, más una clave natural `(fuente, source_id)` para reconocer las recargas.

### 68. ¿Cómo evitáis duplicar provincias y localidades que llegan de varias fuentes?
- **Respuesta:** El loader busca la provincia por nombre y la localidad por (nombre, provincia), y solo las crea si no existen. Madrid, que llega desde CAN y CAT, es una sola fila.
- **Por qué:** Los nombres salen siempre de las tablas del INE, así que coinciden entre fuentes.
- **Decisión:** Nombres oficiales como identidad natural (lo cubre el test `test_misma_provincia_desde_dos_fuentes_es_una_sola`).

### 69. ¿Qué pasa si recargo el mismo fichero?
- **Respuesta:** Se actualizan las entidades existentes (*upsert* por `(fuente, source_id)`) y se conserva su `cod_entidad`. No se crean duplicados.
- **Por qué:** La carga tiene que ser idempotente: se pueden repetir cargas para corregir datos.
- **Decisión:** Tests `test_recargar_no_duplica` y `test_codigos_estables_al_recargar`.

### 70. ¿Por qué SQLite?
- **Respuesta:** Es un solo fichero (`data/warehouse/busquify.db`) y no necesita servidor.
- **Por qué:** Para una práctica con unos pocos miles de registros es suficiente y simplifica la demo. Con SQLAlchemy, pasar a PostgreSQL solo exige cambiar `DATABASE_URL`.
- **Decisión:** SQLite con un ORM, para no atarse al motor.

### 71. ¿Qué índices tenéis?
- **Respuesta:** En nombre, ámbito, código postal, longitud, latitud, fuente, source_id, localidad_codigo y nombre de localidad y provincia. También hay restricciones de unicidad en `(fuente, source_id)`, `(nombre, provincia_codigo)` y `provincias.nombre`.
- **Por qué:** Son los campos por los que filtra la búsqueda y por los que se hace el *upsert*.
- **Decisión:** Indexar según las consultas reales de la API.

### 72. ¿Una entidad sin localidad se guarda?
- **Respuesta:** Sí, con `localidad_codigo = NULL`. Solo se asigna localidad si se conocen tanto el nombre como la provincia.
- **Por qué:** Sin provincia no se puede situar la localidad sin ambigüedad (hay municipios homónimos).
- **Decisión:** Clave foránea opcional, con aviso en el informe.

### 73. ¿Qué es `migrate_schema`?
- **Respuesta:** Adapta una base SQLite antigua: si es de la versión que usaba los códigos de las fuentes, la rehace vacía (se recarga desde `data/raw`), y si a `cargas` le falta la columna `duplicados`, la añade.
- **Por qué:** El esquema cambió durante el desarrollo, y la base de los compañeros tenía que seguir funcionando.
- **Decisión:** Una migración mínima propia en lugar de Alembic, por simplicidad.

## 10. Duplicados (5)

### 74. ¿Cómo detectáis duplicados dentro de un fichero?
- **Respuesta:** `Extractor.preparar` agrupa los registros por la clave de la fuente. Si hay más de uno con la misma clave, se conserva el primero y se avisa indicando si son idénticos o si tienen datos distintos.
- **Por qué:** Un mismo id dos veces en un fichero es un error de exportación.
- **Decisión:** "El primero gana" en CV y CAT, y fusión en CAN.

### 75. ¿Por qué en CAN se fusiona y en las otras no?
- **Respuesta:** En CAN, las filas repetidas son la misma entidad en distintas subáreas, es decir, información complementaria. En CV y CAT, una repetición es un error.
- **Por qué:** Depende del significado de la fuente.
- **Decisión:** `preparar` se sobrescribe solo en Canarias.

### 76. ¿Y los duplicados entre fuentes (la misma ONG en CAT y en CAN)?
- **Respuesta:** No se fusionan: cada una queda como una entidad con su `fuente`.
- **Por qué:** No hay un identificador común (CIF). Comparar por nombre y dirección daría falsos positivos, y cada registro es una inscripción distinta en una administración distinta.
- **Decisión:** No hacer *entity resolution* entre fuentes. Se podría mejorar comparando nombre normalizado y localidad.

### 77. ¿Cómo se cuentan los duplicados en el informe?
- **Respuesta:** `duplicados = total − registros tras preparar`. Por ejemplo, 3 filas de CAN con el mismo número fusionadas en 1 cuentan 2 duplicados.
- **Por qué:** Así se cumple `total = correctos + erróneos + duplicados`.
- **Decisión:** Los duplicados no son ni correctos ni erróneos: son su propia categoría.

### 78. ¿Qué pasa si un registro no tiene clave?
- **Respuesta:** No entra en la detección de duplicados (va a `sin_clave`) y después, en `extraer`, da error "sin id" y se descarta.
- **Por qué:** Sin clave no se puede comparar ni hacer *upsert*.
- **Decisión:** La clave es obligatoria.

## 11. Informes de carga (6)

### 79. ¿Qué contiene el informe de una carga?
- **Respuesta:** Fuente, fichero, total, correctos, reparados, erróneos, duplicados y la lista de incidencias `{source_id, campo, severidad, mensaje}`. Lo devuelven `POST /api/load/{fuente}` y la CLI, y se guarda en la tabla `cargas`.
- **Por qué:** El enunciado pide informar de los errores y de las reparaciones.
- **Decisión:** Un informe estructurado (dataclass `PipelineReport`) y no un simple log de texto.

### 80. ¿Los reparados cuentan como correctos?
- **Respuesta:** Sí. `reparados` es un subconjunto de `correctos`: el registro se guardó y tenía al menos una incidencia "reparado".
- **Por qué:** Un registro reparado está en el almacén y es usable.
- **Decisión:** Se cumple `total = correctos + erróneos + duplicados` y `reparados ≤ correctos`.

### 81. ¿Cuándo una carga queda como "fallida"?
- **Respuesta:** Cuando el fichero no se puede leer, o cuando se procesan registros pero ninguno se guarda (`total > 0` y `correctos == 0`).
- **Por qué:** No queremos que el historial muestre como éxito una carga con cero entidades.
- **Decisión:** Hay tres estados: `en_curso`, `completada` y `fallida`.

### 82. ¿Cómo se ve el historial de cargas?
- **Respuesta:** `GET /api/load/runs?limit=20`, ordenado de la más reciente a la más antigua.
- **Por qué:** Permite auditar qué se ha cargado y cuándo.
- **Decisión:** Persistir cada ejecución, incluidas las fallidas (test `test_historial_de_cargas`).

### 83. ¿Cómo enseñáis el informe en la demo?
- **Respuesta:** Con `cd backend; python -m app.cli cargar valenciana ..\data\pruebas\cv_errores.csv`. Imprime los totales, si "cuadra" la cuenta, un resumen por severidad y campo, y el detalle de cada incidencia. También desde `load.html`.
- **Por qué:** Es la forma más rápida de demostrar el tratamiento de errores con un fichero nuevo.
- **Decisión:** Una CLI específica para la demo, además de la API.

### 84. ¿Cómo sé qué incidencias son de qué registro?
- **Respuesta:** Cada incidencia lleva `source_id` y `campo`. El pipeline también toma las incidencias nuevas de cada registro (`report.incidencias[antes:]`) para decidir si es erróneo o reparado.
- **Por qué:** Así se puede localizar la fila en el fichero original.
- **Decisión:** Incidencias por registro y por campo.

## 12. API y frontend (6)

### 85. ¿Qué endpoints tiene la API?
- **Respuesta:** Cinco API: búsqueda (:8001, `GET /api/search`, `GET /api/search/geojson`), carga (:8002, `POST /api/load`, `DELETE /api/load`, `POST /api/load/{fuente}`, `GET /api/load/runs`) y los tres wrappers (:8101-8103, `GET/POST /registros`). Búsqueda y carga tienen además `GET /api/health`. Cada una documenta su API en `/docs` (Swagger) y `/redoc`.
- **Por qué:** Cubre la API de búsqueda y la de carga que pide el enunciado.
- **Decisión:** REST sobre JSON con OpenAPI generado automáticamente.

### 86. ¿Qué filtros admite la búsqueda?
- **Respuesta:** `q` (nombre), `localidad`, `provincia`, `ambito`, `direccion` (todos con coincidencia parcial, sin distinguir mayúsculas), `codigo_postal` exacto, `fuente`, `bbox` (área del mapa) y paginación `page` y `size` (máx. 200).
- **Por qué:** Son los campos del formulario de búsqueda, donde Tipo = Ámbito.
- **Decisión:** Los filtros se combinan con AND, y la provincia se filtra navegando Entidad → Localidad → Provincia.

### 87. ¿Para qué sirve `/api/search/geojson`?
- **Respuesta:** Devuelve una `FeatureCollection` con las entidades que tienen coordenadas (como mucho 1000, ampliable a 5000) para pintarlas en OpenLayers.
- **Por qué:** GeoJSON es el formato estándar que OpenLayers lee directamente.
- **Decisión:** Un endpoint para la lista (paginado) y otro para el mapa (sin paginar).

### 88. ¿Cómo funciona el mapa?
- **Respuesta:** Es OpenLayers con una capa base de OSM y una capa vectorial de puntos. Al hacer clic se abre un popup con los datos. Todos los textos se escapan con `escapeHtml`.
- **Por qué:** Es el mashup que pide el enunciado. El escape evita inyectar HTML con datos de las fuentes.
- **Decisión:** JS sin build ni framework.

### 89. ¿Cómo se sube un fichero desde la web?
- **Respuesta:** Desde `load.html`, que hace un `POST multipart` a `/api/load/{fuente}`. El fichero se guarda en `data/raw/{fuente}/` con una marca de tiempo, se procesa y se muestra el informe.
- **Por qué:** La marca de tiempo evita sobrescribir ficheros anteriores y deja constancia de lo cargado.
- **Decisión:** El formulario de carga usa el mismo pipeline que la CLI.

### 90. ¿Qué pasa al arrancar la aplicación por primera vez?
- **Respuesta:** `lifespan` crea las tablas y aplica `migrate_schema`. No carga datos: el almacén se llena desde la página de carga (casillas por fuente) o con la CLI, y se vacía con «Borrar almacén de datos».
- **Por qué:** La aplicación funciona nada más arrancarla, sin pasos manuales.
- **Decisión:** Un *bootstrap* idempotente: solo se ejecuta si la tabla está vacía.

## 13. Tests (5)

### 91. ¿Qué tests tenéis?
- **Respuesta:** `test_comun` (teléfonos, emails, URL, CP), uno por extractor (`test_extractor_*`) con registros reales y erróneos, `test_geocoder`, `test_carga_ficheros` (el `cargar` de cada extractor), `test_pipeline` (recarga sin duplicar, códigos estables, localidad y provincia compartidas, historial, fichero ilegible → fallida, API de carga), `test_search` y `test_health`. Se ejecutan con `python -m pytest`.
- **Por qué:** Cubren cada capa por separado y también el flujo completo.
- **Decisión:** Fixtures con registros reales de cada fuente más errores añadidos a propósito.

### 92. ¿Cómo evitáis que los tests abran el navegador o ensucien la base real?
- **Respuesta:** `conftest.py` pone `GEOCODIFICACION_ACTIVA=false`, una caché vacía temporal, `DATABASE_URL` hacia una base temporal y `RAW_DATA_DIR` vacío. Las sesiones usan SQLite en memoria.
- **Por qué:** Los tests tienen que ser rápidos, reproducibles y no depender de la red.
- **Decisión:** Aislar los tests mediante variables de entorno.

### 93. ¿Cómo comprobáis que el informe cuadra?
- **Respuesta:** Los tests del pipeline comprueban `total = correctos + erróneos + duplicados`, y la CLI imprime "cuadra" o "NO CUADRA" en cada carga.
- **Por qué:** Es la invariante principal del informe.
- **Decisión:** Una invariante comprobada tanto en los tests como en tiempo de ejecución.

### 94. ¿Qué ficheros de prueba tenéis para la demo?
- **Respuesta:** `data/pruebas/{cv,can,cat}_errores.*`, con errores puestos a propósito, y las versiones reducidas en `data/pruebas/reducidos/`.
- **Por qué:** El profesor puede dar un fichero nuevo con errores, y hay que haber probado antes casos parecidos.
- **Decisión:** Ficheros pequeños, para que la carga y su informe se lean en pantalla.

### 95. Si el profesor os da un fichero con un error nuevo, ¿qué haríais?
- **Respuesta:** Cargarlo con la CLI y leer el informe. Si el error no se detecta, añadir la regla en `dominio/normalizacion.py` (si es compartida) o en el extractor, con su test, y volver a cargar. El *upsert* actualiza los registros sin duplicar.
- **Por qué:** Las reglas están centralizadas y probadas, así que añadir una es local.
- **Decisión:** Cada reparación nueva lleva su caso en `test_comun` o en el test del extractor.

## 14. Alternativas y mejoras (5)

### 96. ¿Por qué no usar Google Maps u otro geocodificador?
- **Respuesta:** Google necesita una clave y facturación, y sus condiciones limitan almacenar los resultados. La API de Nominatim sería más rápida y estable que Selenium, pero se sigue la técnica del material de apoyo (automatizar una web con Selenium).
- **Por qué:** Necesitamos guardar las coordenadas en el almacén.
- **Decisión:** Selenium sobre el visor de CartoCiudad (y gps-coordinates.net para la inversa), con el inconveniente de la lentitud y de depender del HTML de la web, que se compensan con la caché.

### 97. ¿Por qué no usar Pandas?
- **Respuesta:** Se procesa registro a registro con la librería estándar (`csv`, `xml.etree`, `json`).
- **Por qué:** Cada registro necesita lógica propia e incidencias individuales. Pandas aporta poco en un flujo fila a fila y es una dependencia pesada.
- **Decisión:** Librería estándar en los extractores.

### 98. ¿Qué limitaciones conocéis?
- **Respuesta:** La separación de palabras de CAT es heurística (no separa preposiciones). No se resuelven duplicados entre fuentes. La carga del CSV no detecta otro separador ni otra codificación. La primera geocodificación sin caché es lenta. Y el ámbito de CAT depende de lo que deduce la IA del nombre.
- **Por qué:** Son compromisos conscientes que quedan indicados como aviso en el informe.
- **Decisión:** Documentar las limitaciones en lugar de ocultarlas.

### 99. ¿Qué mejoraríais con más tiempo?
- **Respuesta:** Detección automática de separador y codificación. Un diccionario de catalán para separar palabras. *Entity resolution* entre fuentes por nombre normalizado y localidad. El conversor de coordenadas como proceso independiente. Búsqueda de texto completo (FTS5). Y una carga asíncrona con progreso para ficheros grandes.
- **Por qué:** Son los puntos débiles detectados en las pruebas.
- **Decisión:** Se priorizó tener un pipeline correcto y trazable antes que estas mejoras.

### 100. ¿Por qué ETL y no ELT (cargar en bruto y transformar en la base)?
- **Respuesta:** Se transforma en Python antes de cargar, y en la base solo entran datos ya homogéneos. El original se conserva en `datos_origen`.
- **Por qué:** Las transformaciones (geocodificación HTTP, tablas del INE, heurísticas de texto, emails) son difíciles de expresar en SQL, y el enunciado describe extractores que transforman antes del almacén.
- **Decisión:** ETL clásico, con la trazabilidad del dato original dentro del almacén.
