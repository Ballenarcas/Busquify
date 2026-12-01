# Esquema global de Busquify

El almacén sigue el diagrama del enunciado 2026-27 y separa las tres entidades del modelo: `entidades`, `localidades` y `provincias`. `cargas` conserva el historial de ejecución del ETL.

## Entidades

| Atributo UML | Columna | Uso |
| --- | --- | --- |
| `cod_entidad` | `entidades.cod_entidad` | Clave primaria **autogenerada** por el almacén (entero autoincremental) en las tres fuentes. La API la expone también como `id`. |
| `nombre` | `entidades.nombre` | Denominación de la entidad. |
| `ambito` | `entidades.ambito` | Valor de la enumeración oficial definida abajo. |
| `direccion` | `entidades.direccion` | Dirección ya compuesta o copiada del origen. |
| `codigo_postal` | `entidades.codigo_postal` | Código postal cuando la fuente lo proporciona. |
| `longitud`, `latitud` | `entidades.longitud`, `entidades.latitud` | Coordenadas WGS84; se convierten desde UTM en Valencia. |
| `descripcion` | `entidades.descripcion` | Nulo si no hay correspondencia en el origen. |
| `contacto` | `entidades.contacto` | Teléfono y correo concatenados cuando existen. |
| `URL` | `entidades.url` | Dirección web de la entidad. |
| `en_localidad` | `entidades.localidad_codigo` | Clave foránea a `localidades.codigo`. La provincia se obtiene a través de la localidad. |

Se guardan además `fuente`, `source_id` y `datos_origen` para identificar la fila fuente, resolver actualizaciones y mantener trazabilidad. La clave única es `(fuente, source_id)`.

## Localidad y provincia

| Tabla | Columnas | Identidad natural |
| --- | --- | --- |
| `provincias` | `codigo` (**autogenerado**), `nombre` | `nombre` (único). El nombre sale siempre de la tabla de provincias del INE. |
| `localidades` | `codigo` (**autogenerado**), `nombre`, `provincia_codigo` → `provincias` (`en_provincia`) | `(nombre, provincia_codigo)` (único) |

El loader busca la provincia por nombre y la localidad por (nombre, provincia). Si existen, reutiliza su código; si no, las crea y la base de datos les asigna uno nuevo. Así, una misma provincia o localidad que llega desde dos fuentes es una sola fila: por ejemplo, Madrid, que aparece en Canarias y en Catalunya.

Los códigos de las fuentes no se usan como códigos del almacén:
- Valencia: `cod_ine_mun` es el código INE y solo sirve para obtener el nombre oficial del municipio y la provincia.
- Catalunya: el CP solo sirve para validar y obtener la provincia.
- Canarias: `direccion_municipio_id` **no es el código INE**, sino una numeración propia (35001 es Las Palmas de Gran Canaria; en el INE, 35001 es Agaete). Solo se usa su prefijo de provincia.

## Enumeración `ambito`

`MAYORES`, `DISCAPACIDAD`, `SALUD_MENTAL`, `INFANCIA_Y_JUVENTUD`, `MUJER`, `MIGRACION`, `INCLUSION_SOCIAL`, `EDUCACION_Y_FORMACION`, `EMPLEO_E_INSERCION_LABORAL`, `SALUD_Y_ATENCION_SOCIOSANITARIA`, `VOLUNTARIADO_Y_PARTICIPACION_COMUNITARIA` y `CULTURA_Y_DESARROLLO_COMUNITARIO`.

## Mappings

La definición completa, con transformaciones y comentarios y el ámbito valor por valor, está en las hojas de mapping de `docs/mappings/`:
`mapping_CV.docx`, `mapping_CAT.docx` y `mapping_CAN.docx`. Los esquemas inferidos de las fuentes están en `docs/esquemas/`.

Resumen:

| Busquify | Canarias (JSON) | Catalunya (XML) | Valencia (CSV) |
| --- | --- | --- | --- |
| `cod_entidad` | Autogenerado (clave de carga: `numero_registro`, duplicados fusionados) | Autogenerado (clave de carga: `n_mero_registre`) | Autogenerado (clave de carga: `id`) |
| `nombre` | `denominacion` | `nom_de_l_entitat` (separación heurística de palabras) | `nombre` |
| `ambito` | `area_id` y, en el área 08 "Varios", `subarea_id` | IA a partir del nombre, la naturaleza y la web (caché en `data/cache/ambitos.json`) | `sector`, con excepciones por `tipo_centro` |
| `direccion` | Tipo de vía expandido + vía + número + complemento, sin repeticiones | `adre_a` (separación heurística) | `domici` |
| `codigo_postal` | Geocodificación | `codi_postal` (validado y reparado; si su provincia no es la del municipio INE, se corrige el prefijo) | Geocodificación inversa |
| `longitud`, `latitud` | Geocodificación | Geocodificación | `x_25830`, `y_25830`: EPSG:25830 → WGS84 |
| `descripcion` | `subarea_nombre` o `area_nombre` | `naturalesa` | `tipo_centro` + titular (`entidad`) |
| `contacto` | `telefono_1`, `telefono_2` normalizados | Teléfonos separados y validados + email con el punto restaurado | `telefono` validado + `email` (sin `zero@gva.es`) |
| `URL` | `pagina_web` (esquema y `www.` reparados) | `web` (puntos restaurados) | Sin correspondencia |
| Localidad | Código autogenerado / nombre oficial INE buscado por nombre | Código autogenerado / `municipi` restaurado con la tabla del INE | Código autogenerado / nombre oficial INE por `cod_ine_mun` |
| Provincia | Código autogenerado / tabla INE por `direccion_provincia_id` (si es `_U`, prefijo del municipio) | Código autogenerado / tabla INE por el prefijo del CP | Código autogenerado / tabla INE por el prefijo de `cod_ine_mun` |

Las definiciones ejecutables están en `backend/app/aplicacion/extractores/` (un extractor por fuente más `dominio/normalizacion.py` con las validaciones y reparaciones compartidas). Cada extractor carga además el fichero de su fuente (`cargar`). Los datos se cargan desde la página de carga, `POST /api/load` o la CLI; las recargas usan upsert por `(fuente, source_id)`.

El estado de una carga será `fallida` cuando termine de procesar registros pero no consiga importar ninguno; así el historial no presenta como éxito una carga con cero entidades válidas.
