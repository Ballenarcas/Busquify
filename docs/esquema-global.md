# Esquema global de Busquify

El almacén sigue el UML del enunciado 2026-27: `entidades` →(en_localidad)→
`localidades` →(en_provincia)→ `provincias`. `cargas` guarda el historial del
ETL. El diagrama ER y la justificación de las columnas extra están en
[`arquitectura.md`](arquitectura.md#3-modelo-de-datos).

## Entidad

| Atributo UML | Columna | Uso |
| --- | --- | --- |
| `cod_entidad` | `entidades.cod_entidad` | Código de la fuente (Canarias `numero_registro`, C. Valenciana `ni_centro`); si no lo hay (Catalunya), el id interno. |
| `nombre` | `entidades.nombre` | Obligatorio: sin nombre el registro se descarta. |
| `ambito` | `entidades.ambito` | `Enum` + `CHECK` con los 12 valores de abajo. |
| `direccion` | `entidades.direccion` | Compuesta (Canarias) o copiada del origen. |
| `codigo_postal` | `entidades.codigo_postal` | 5 dígitos; se repara si faltan ceros y se anula si su provincia no existe. |
| `longitud`, `latitud` | `entidades.longitud`, `entidades.latitud` | WGS84 dentro de la comunidad de la fuente. |
| `descripcion` | `entidades.descripcion` | Ninguna fuente la publica. |
| `contacto` | `entidades.contacto` | Teléfonos (9 dígitos) y emails válidos, separados por ` / `. |
| `URL` | `entidades.url` | Con `https://` si faltaba el esquema. |
| en_localidad | `entidades.localidad_codigo` | FK a `localidades.codigo`. |

Columnas extra: `fuente`, `source_id` (clave única con `fuente`), `datos_origen`,
`creado_en`, `actualizado_en`.

## Localidad y provincia

- `localidades(codigo, nombre, provincia_codigo → provincias.codigo)`.
  El código es el **INE municipal** cuando la fuente lo publica (Canarias, C.
  Valenciana) y **`{provincia}-{nombre normalizado}`** cuando no (Catalunya, p. ej.
  `08-santcugatdelvalles`). No se usa el CP: un municipio tiene varios.
- `provincias(codigo, nombre)`: código INE de 2 dígitos y nombre canónico.
  Se toma del origen si el código existe; si no, del CP reparado o del INE
  municipal. Si el origen trae provincia y el CP o el municipio apuntan a otra,
  se registra un aviso semántico.

## Enumeración `ambito`

`MAYORES`, `DISCAPACIDAD`, `SALUD_MENTAL`, `INFANCIA_Y_JUVENTUD`, `MUJER`,
`MIGRACION`, `INCLUSION_SOCIAL`, `EDUCACION_Y_FORMACION`,
`EMPLEO_E_INSERCION_LABORAL`, `SALUD_Y_ATENCION_SOCIOSANITARIA`,
`VOLUNTARIADO_Y_PARTICIPACION_COMUNITARIA` y `CULTURA_Y_DESARROLLO_COMUNITARIO`.

## Mappings por fuente

| Busquify | Canarias (JSON) | Catalunya (XML) | C. Valenciana (CSV) |
| --- | --- | --- | --- |
| `source_id` | `numero_registro` | `n_mero_registre` | `ni_centro` (no `id`: es el correlativo de la exportación) |
| `cod_entidad` | `numero_registro` | Id interno autogenerado | `ni_centro` |
| `nombre` | `denominacion` | `nom_de_l_entitat` | `nombre` |
| `ambito` | `area_nombre` → enumeración | Sin correspondencia: `VOLUNTARIADO_Y_PARTICIPACION_COMUNITARIA` (aviso por carga) | `sector` → enumeración |
| `direccion` | `direccion_tipo_via` + `direccion_nombre_via` + `direccion_numero` + `direccion_complemento` (`_U` se omite) | `adre_a` | `domici` |
| `codigo_postal` | Sin correspondencia (aviso por carga) | `codi_postal` (reparado a 5 dígitos) | Sin correspondencia (aviso por carga) |
| Localidad (código) | `direccion_municipio_id` | `08-` + `municipi` normalizado (provincia del CP) | `cod_ine_mun` |
| Localidad (nombre) | `direccion_municipio_nombre` | `municipi` | `municipio` |
| Provincia | `direccion_provincia_id` / `direccion_provincia_nombre`; si es `_U` o `99`, del INE municipal | Dos primeros dígitos del CP reparado | `provincia` (`València/Valencia` → `46`); si no, INE municipal |
| `longitud`, `latitud` | Nulas; geocodificadas con `--geocodificar` | Nulas; geocodificadas con `--geocodificar` | `x_25830`, `y_25830` (o `WKT`) UTM huso 30 → WGS84 vía el conversor |
| `descripcion` | Nula | Nula | Nula |
| `contacto` | `telefono_1`, `telefono_2` | `tel_fon`, `tel_fon_m_bil`, `correu_electr_nic` | `telefono`, `email` |
| `URL` | `pagina_web` | `web` | Sin correspondencia |

### Ámbitos de origen

| Canarias `area_nombre` | C. Valenciana `sector` | Ámbito |
| --- | --- | --- |
| Tercera Edad | PERSONAS MAYORES | `MAYORES` |
| Discapacidad, Centros Ocupacionales | PERSONAS CON DISCAPACIDAD | `DISCAPACIDAD` |
| — | PERSONAS CON ENFERMEDAD MENTAL | `SALUD_MENTAL` |
| Menores Y Juventud | INFANCIA | `INFANCIA_Y_JUVENTUD` |
| Mujer | MUJERES | `MUJER` |
| — | PERSONAS MIGRANTES | `MIGRACION` |
| Exclusión Social | POBLACIÓN EN GENERAL Y COLECTIVOS SOCIALMENTE DESFAVORECIDOS | `INCLUSION_SOCIAL` |
| Drogodependencia | — | `SALUD_Y_ATENCION_SOCIOSANITARIA` |
| Varios, Voluntariado | — | `VOLUNTARIADO_Y_PARTICIPACION_COMUNITARIA` |
| Cualquier otro valor | Cualquier otro valor | `INCLUSION_SOCIAL` (reparado, con el valor original) |

Además de estos campos, cada atributo admite alias genéricos con o sin acentos
(`C.P.`, `codigo_postal`, `codi_postal`; `adreça`, `adre_a`). Para un dataset
homólogo basta con añadir sus cabeceras a la lista de alias de su fuente en
`backend/app/etl/mappings.py`.
