# Esquema de la fuente: Comunitat Valenciana (CSV)

**Dataset:** Centros inclusivos de la Comunitat Valenciana
**Fichero analizado:** `entidades_CV.csv`, con 1.697 registros y 21 columnas.

## Formato

| Aspecto | Valor |
| --- | --- |
| Codificación | UTF-8 con BOM |
| Separador | `,` |
| Comillas | `"`. Las comillas internas van duplicadas (`""VIRGEN DEL PILAR""`) |
| Cabecera | Sí, en la primera línea |
| Nulos | Cadena vacía |
| Coordenadas | UTM ETRS89 huso 30N (EPSG:25830), tanto en `WKT` como en `x_25830` / `y_25830` |

## Columnas

"Vacíos" indica en cuántos de los 1.697 registros la columna llega sin valor.

| # | Columna | Tipo | Vacíos | Ejemplo | Observaciones |
| --- | --- | --- | --- | --- | --- |
| 1 | `WKT` | cadena (WKT) | 0 | `POINT (698055 4211247)` | Mismas coordenadas que `x_25830` / `y_25830` |
| 2 | `id` | entero | 0 | `1` | Único. Clave del registro en el fichero |
| 3 | `ni_centro` | entero | 32 | `29` | Nº de inscripción del centro. **13 valores repetidos** |
| 4 | `tipo_centro` | categoría (64 valores) | 0 | `CENTROS SOCIALES` | Tipología del centro |
| 5 | `nombre` | cadena | 0 | `CENTRO SOCIAL DE SAN MIGUEL DE SALINAS` | En mayúsculas |
| 6 | `max` | entero | 32 | `40` | Plazas autorizadas |
| 7 | `entidad` | cadena | 0 | `AYUNTAMIENTO DE LOS MONTESINOS` | Titular del centro |
| 8 | `domici` | cadena | 8 | `PZA.DE LA IGLESIA, 2` | Dirección con abreviaturas |
| 9 | `leyenda` | categoría (9 valores) | 0 | `Entidad Local` | Tipo de titular |
| 10 | `cod_ine_mun` | cadena de 5 dígitos | 0 | `03903` | Código INE de municipio, con cero inicial. Prefijos: 03, 12, 46 |
| 11 | `provincia` | categoría | 0 | `Alacant/Alicante` | Nombre bilingüe |
| 12 | `comarca` | cadena | 0 | `el Baix Segura/La Vega Baja` | |
| 13 | `municipio` | cadena | 0 | `Los Montesinos` | |
| 14 | `sector` | categoría (7 valores) | 0 | `PERSONAS MAYORES` | Colectivo atendido. Es la columna clave para el ámbito |
| 15 | `clasificacion` | categoría | 0 | `SIN RESOLUCIÓN` | Casi igual que `sector`, pero con `SIN RESOLUCIÓN` en 32 registros |
| 16 | `pobtotal` | entero | 32 | `4912` | Población del municipio |
| 17 | `email` | cadena | 166 | `zero@gva.es` | **`zero@gva.es` aparece 413 veces y es un valor de relleno** |
| 18 | `telefono` | cadena | 9 | `966721087` | 84 valores que no son 9 dígitos (68 de un solo dígito; otros de 3, 8, 10, 12 o 19-20 caracteres, varios números juntos) |
| 19 | `f_resolu` | fecha `AAAA-MM-DD hh:mm:ss` | 123 | `1995-09-12 00:00:00` | Fecha de resolución de la autorización |
| 20 | `x_25830` | entero | 0 | `698055` | UTM X (este) |
| 21 | `y_25830` | entero | 0 | `4211247` | UTM Y (norte) |

## Valores de `sector`

| Valor | Registros |
| --- | --- |
| PERSONAS MAYORES | 743 |
| PERSONAS CON DISCAPACIDAD | 419 |
| PERSONAS CON ENFERMEDAD MENTAL | 244 |
| POBLACIÓN EN GENERAL Y COLECTIVOS SOCIALMENTE DESFAVORECIDOS | 243 |
| PERSONAS MIGRANTES | 41 |
| INFANCIA | 5 |
| MUJERES | 2 |

## Incoherencias detectadas

- 1 centro de tipo `HOGARES Y CLUBS PARA PERSONAS MAYORES` tiene sector `PERSONAS CON DISCAPACIDAD`.
- 1 centro de tipo `CENTRO ESPECÍFICO PARA ENFERMOS MENTALES CRÓNICOS (CEEM)` tiene sector `PERSONAS CON DISCAPACIDAD`.
- No hay código postal en ninguna columna.
