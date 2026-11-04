# Guía de la demo (Entrega 1)

Guion de 10 minutos para enseñar el ETL. Todos los comandos se ejecutan desde
`backend/` con el entorno virtual activado.

## Antes de la demo (5 minutos)

1. Activa el entorno e instala dependencias si hace falta:

   ```powershell
   .\.venv\Scripts\Activate.ps1
   pip install -r backend\requirements.txt
   ```

2. Comprueba que están los tres datasets en `data/raw/` (no se versionan):

   ```
   data/raw/canarias/datos-abiertos-csv-segundo-trimestre26.json
   data/raw/catalunya/Entitats_ONGD_pretty.xml
   data/raw/valenciana/entidades_CV.csv
   ```

3. Comprueba que los tests pasan (desde la raíz del repo):

   ```powershell
   python -m pytest -q
   ```

   Debe mostrar `17 passed`.

4. Ten abierta esta guía y una terminal en `backend/`.

## Guion

### 1. Contexto (30 s)

> "La entrega 1 es el ETL: leemos los ficheros de las tres administraciones,
> los mapeamos a un esquema global común y los dejamos en un almacén propio con
> un informe de incidencias. La API y el frontend son de la entrega 2."

### 2. Carga completa (2 min)

```powershell
python -m app.cli --todas --reiniciar --muestra 3
```

Qué señalar en la salida:

- Cada fuente se procesa con su extractor (`[canarias]`, `[catalunya]`, `[valenciana]`).
- **Canarias**: 810 registros, 749 entidades (la clave natural evita duplicados
  entre registros repetidos del origen). 810 avisos: la fuente no publica CP.
- **Catalunya**: 765 registros y 765 entidades, sin incidencias; el CP se usa
  además como código de localidad, como indica la hoja de mapping.
- **Valencia**: 1697 registros y 1697 entidades, 1697 reparaciones porque las
  coordenadas vienen en UTM y se convierten a WGS84.
- Al final: **3211 entidades, 624 localidades y 18 provincias** en el almacén.

Si se pregunta por los avisos: son datos que la fuente no publica; no impiden la
carga y quedan registrados.

### 3. Estado del almacén (1 min)

```powershell
python -m app.cli --resumen --muestra 6
```

- Totales por fuente, localidades y provincias.
- Historial de las últimas cargas con estado `completada`.
- Muestra de entidades: se ve la normalización (provincia derivada, CP,
  coordenadas WGS84) y que conviven las tres fuentes en el mismo esquema.

### 4. Dataset "nuevo" con otras cabeceras (2 min)

El fichero `demo/valencia_headers_alternativos.csv` tiene los mismos datos con
cabeceras distintas: `denominación`, `domicilio`, `correo electrónico`,
delimitador `;` y dos centros nuevos.

```powershell
python -m app.cli --fichero ..\demo\valencia_headers_alternativos.csv
```

Qué demostrar:

- **No se indica la fuente**: el CLI la detecta por la cabecera (`[valenciana]`).
- **No hay cambios de código**: los alias de `mappings.py` resuelven las
  variantes con acentos y el extractor detecta el `;`.
- Las coordenadas `x_25830`/`y_25830` se convierten a WGS84 (`reparado`).
- Las dos entidades se suman a las 3211 anteriores (3213) y sus provincias ya
  existen en el catálogo (`València` y `Alacant`): se ha integrado un fichero
  que no estaba en el enunciado sin tocar código.

### 5. Informe de incidencias (2 min)

```powershell
python -m app.cli --fichero ..\demo\canarias_incidencias.json
```

Tres filas con tres comportamientos:

| Fila | Qué pasa | Severidad |
| --- | --- | --- |
| `DEMO-001` | CP `3500-4` se repara a `35004`; URL sin esquema → `https://` | `reparado` |
| `DEMO-002` | No tiene nombre: se descarta, pero la carga continúa | `error` |
| `DEMO-003` | Solo trae nombre de provincia: se resuelve el código (`28`) y se guardan lat/lon | `aviso` (sin CP) |

Resultado: 3 registros, 2 correctos, 1 descartado. **Ninguna fila mala tumba la
carga**, y todo queda en la tabla `cargas`. El almacén pasa a 3215 entidades.

### 6. Ambigüedad controlada (1 min)

```powershell
python -m app.cli --fichero ..\demo\ambigua.csv
```

`demo/ambigua.csv` solo tiene `nombre, municipio, provincia`, que encaja igual de
bien con las tres fuentes. El CLI **no adivina**: avisa y pide la fuente.

```powershell
python -m app.cli --fuente canarias --fichero ..\demo\ambigua.csv
```

### 7. Tests (1 min)

```powershell
cd ..
python -m pytest -q
```

`17 passed`: extractores, transformación, pipeline idempotente, detección de
fuente, CSV con BOM, XML con namespace, JSON Lines, alias con acentos y UTM.

### 8. Cierre (30 s)

> "Queda para la entrega 2 la API de carga y consulta, el formulario con mapa y
> los wrappers de consulta directa. El pipeline y el almacén ya están listos
> para que la API solo tenga que llamar a `run_pipeline`."

## Plan B

| Problema | Solución |
| --- | --- |
| `data/raw` vacío | Hacer la demo solo con `demo/*.csv` y `demo/*.json`; el resto del guion funciona igual. |
| `ModuleNotFoundError: pyproj` | `pip install -r backend\requirements.txt` |
| "Dataset ambiguo" | Añadir `--fuente <canarias|catalunya|valenciana>`. |
| El almacén está bloqueado | Cerrar otros procesos y repetir, o usar `$env:DATABASE_URL="sqlite:///demo.db"`. |
| Acentos raros en la consola | `chcp 65001` antes de ejecutar; el CLI ya fuerza UTF-8. |
| Quieres empezar de cero | `--reiniciar` borra el almacén y lo recrea. |

## Preguntas que pueden caer

- **¿Por qué SQLite?** No hay servidor que instalar; el almacén es un fichero y
  cambiar a PostgreSQL es cambiar `DATABASE_URL`.
- **¿Cómo evitáis duplicados?** Clave natural `(fuente, source_id)` y upsert;
  recargar actualiza en vez de duplicar.
- **¿Qué pasa si cambia el formato del fichero?** Se añade un alias en
  `mappings.py`; los extractores ya toleran BOM, delimitadores, namespaces y
  JSON Lines.
- **¿De dónde sale la provincia si la fuente no la trae?** De los dos primeros
  dígitos del CP o del código INE municipal (tabla de 52 provincias).
- **¿Qué diferencia hay entre aviso, reparado y error?** Aviso: falta un dato no
  crítico. Reparado: se corrigió automáticamente. Error: el registro se
  descarta.
- **¿Por qué no hay API?** Porque la entrega 1 es "código + demo" del ETL; la API
  de carga y consulta entra en la entrega 2 según el calendario.
