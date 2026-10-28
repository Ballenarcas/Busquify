# Esquema global de Busquify

El almacén sigue el diagrama del enunciado 2026-27 y separa las tres entidades del modelo: `entidades`, `localidades` y `provincias`. `cargas` conserva el historial de ejecución del ETL.

## Entidades

| Atributo UML | Columna | Uso |
| --- | --- | --- |
| `cod_entidad` | `entidades.cod_entidad` | Código de entidad. Se copia desde Canarias (`numero_registro`) y Valencia (`ni_centro`); si la fuente no lo proporciona se autogenera a partir del id interno. |
| `nombre` | `entidades.nombre` | Denominación de la entidad. |
| `ambito` | `entidades.ambito` | Valor de la enumeración oficial definida abajo. |
| `direccion` | `entidades.direccion` | Dirección ya compuesta o copiada del origen. |
| `codigo_postal` | `entidades.codigo_postal` | Código postal cuando la fuente lo proporciona. |
| `longitud`, `latitud` | `entidades.longitud`, `entidades.latitud` | Coordenadas WGS84; se convierten desde UTM cuando la fuente las publica en ese sistema. |
| `descripcion` | `entidades.descripcion` | Nulo si no hay correspondencia en el origen. |
| `contacto` | `entidades.contacto` | Teléfono y correo concatenados cuando existen. |
| `URL` | `entidades.url` | Dirección web de la entidad. |
| — | `entidades.localidad_codigo` | Clave foránea a `localidades.codigo`. |
| — | `entidades.provincia_codigo` | Clave foránea a `provincias.codigo`. |

Se guardan además `fuente`, `source_id` y `datos_origen` para identificar la fila fuente, resolver actualizaciones y mantener trazabilidad. La clave única es `(fuente, source_id)`.

## Localidad y provincia

`localidades(codigo, nombre)` y `provincias(codigo, nombre)` son catálogos referenciados desde cada entidad. Si el dataset no contiene un código oficial de localidad, se usa el código postal tal como indica la hoja de mapping de Catalunya. El código provincial se toma del origen cuando existe y, si no, se deriva del código postal o del código INE municipal con la tabla de provincias.

## Enumeración `ambito`

`MAYORES`, `DISCAPACIDAD`, `SALUD_MENTAL`, `INFANCIA_Y_JUVENTUD`, `MUJER`, `MIGRACION`, `INCLUSION_SOCIAL`, `EDUCACION_Y_FORMACION`, `EMPLEO_E_INSERCION_LABORAL`, `SALUD_Y_ATENCION_SOCIOSANITARIA`, `VOLUNTARIADO_Y_PARTICIPACION_COMUNITARIA` y `CULTURA_Y_DESARROLLO_COMUNITARIO`.

## Mappings usados

| Busquify | Canarias (JSON) | Catalunya (XML) | Valencia (CSV) |
| --- | --- | --- | --- |
| `cod_entidad` | `numero_registro` | Autogenerado | `ni_centro` |
| `nombre` | `denominacion` | `nom_de_l_entitat` | `nombre` |
| `ambito` | `area_nombre`, mapeado a la enumeración | Constante `VOLUNTARIADO_Y_PARTICIPACION_COMUNITARIA` | `sector`, normalizado a la enumeración |
| `direccion` | Concatenación de tipo, vía, número y complemento; `_U` se omite | `adre_a` | `domici` |
| `codigo_postal` | Sin correspondencia | `codi_postal` | Sin correspondencia |
| `localidad` | `direccion_municipio_id`, `direccion_municipio_nombre` | CP como código; `municipi` como nombre | `cod_ine_mun`, `municipio` |
| `provincia` | `direccion_provincia_id`, `direccion_provincia_nombre` | Dos primeros dígitos del CP; nombre derivado | Dos primeros dígitos del código INE; nombre normalizado |
| `longitud`, `latitud` | Nulos | Nulos | Conversión desde `x_25830`, `y_25830` a WGS84 |
| `descripcion` | Nulo | Nulo | Nulo |
| `contacto` | `telefono_1`, `telefono_2`; `_U` se omite | Teléfono fijo/móvil y correo concatenados | `telefono` y `email` concatenados |
| `URL` | `pagina_web`; `_U` se omite | `web` | Sin correspondencia |

Las definiciones ejecutables están en `backend/app/etl/mappings.py` y `backend/app/etl/transform.py`. El CLI (`python -m app.cli`) procesa los datasets y las cargas usan upsert por `(fuente, source_id)`.

Además de los campos de la tabla, cada atributo admite alias genéricos y variantes
con o sin acentos (`C.P.`, `codigo_postal`, `codi_postal`; `adreça`, `adre_a`).
Para incorporar un dataset homólogo basta con añadir sus cabeceras a la lista de
alias de la fuente correspondiente; el resto del pipeline no cambia.

El estado de una carga será `fallida` cuando termine de procesar registros pero no consiga importar ninguno; así el historial no presenta como éxito una carga con cero entidades válidas.
