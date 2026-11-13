# Guía de la demo (Entrega 1)

Guion de unos 12 minutos. Los comandos se ejecutan desde `backend/` con el
entorno virtual activado. La arquitectura que se defiende está en
[`arquitectura.md`](arquitectura.md).

## Antes de la demo

1. Dependencias: `pip install -r backend\requirements.txt`.
2. Datasets en `data/raw/` (no se versionan):

   ```
   data/raw/canarias/datos-abiertos-csv-segundo-trimestre26.json
   data/raw/catalunya/Entitats_ONGD_pretty.xml
   data/raw/valenciana/entidades_CV.csv
   ```

3. Tests desde la raíz: `python -m pytest -q` → `45 passed`.
4. Para la geocodificación hace falta Edge (por defecto), Chrome o Firefox
   (`$env:GEOCODER_NAVEGADOR="chrome"`). Hazla una vez antes para tener la caché
   en `data/warehouse/geocache.json`.
5. Dos terminales en `backend/`: una para los servicios y otra para el CLI.

## Guion

### 1. Contexto (30 s)

> "Leemos tres fuentes en formatos distintos a través de un wrapper REST por
> fuente, las mapeamos al esquema global, validamos y reparamos, y cargamos en
> nuestro almacén con un informe de incidencias."

### 2. Servicios (2 min) — terminal 1

```powershell
python -m app.servicios
```

- Arranca 4 procesos: Wrapper_CAN (8101), Wrapper_CAT (8102), Wrapper_CV (8103)
  y el conversor de coordenadas (8100).
- Abrir `http://127.0.0.1:8102/docs` → `GET /registros` → *Try it out* con
  `limit=2`: **el XML de Catalunya sale como JSON**, paginado (`total`, `offset`).
- Abrir `http://127.0.0.1:8100/docs` → `GET /utm` con `x=724558`, `y=4371330`.

### 3. Carga completa (2 min) — terminal 2

```powershell
python -m app.cli --todas --reiniciar --muestra 3
```

| Fuente | Registros | Cargadas | Qué señalar |
| --- | --- | --- | --- |
| Canarias | 810 | 749 | 61 duplicados por `numero_registro`: la misma entidad aparece en varias áreas; se conserva la primera. 8 provincias `_U` reparadas desde el municipio. Un único aviso «no proporciona código postal». |
| Catalunya | 765 | 765 | Avisos de email: el export quita los puntos (`gmailcom`) y no se guardan. Un aviso de ámbito por carga. |
| C. Valenciana | 1697 | 1664 | 1664 coordenadas UTM convertidas por el conversor HTTP. 33 duplicados por `ni_centro` y 7 probables duplicados (mismo nombre y dirección). |

Al final: **3178 entidades, 528 localidades, 18 provincias**.

### 4. Catálogo de errores (3 min)

Las muestras de `demo/errores/` tienen 12 filas por fuente con los errores del
enunciado.

```powershell
python -m app.cli --fichero ..\demo\errores\canarias_errores.json
```

- Fila sin `denominacion` → **error**, se descarta.
- `ERE2018CA00001` y `ERE2022TF00012` repetidos → **duplicado**, error.
- Provincia `99 Desconocida` → **reparado** a 38 desde el municipio.
- Provincia 38 con municipio `35030` → **aviso semántico**.

```powershell
python -m app.cli --fichero ..\demo\errores\catalunya_errores.xml
```

- CP `8006` → **reparado** a `08006`, y la provincia sale `08` (antes salía `80`).
- CP `99033` → **aviso**, se anula (provincia 99 no existe).
- Campo de teléfono con dos números en líneas distintas → se guardan los dos.
- Email `juliamargarita@yahooes(personal)` → **aviso**, no se guarda.

```powershell
python -m app.cli --fichero ..\demo\errores\valenciana_errores.csv
```

- `POINT (9999999 9999999)` → **error**: fuera de la Comunitat Valenciana.
- Fila sin `y_25830` → se usa el `WKT`.
- Dénia con código INE `03063` y provincia València → **aviso semántico**.

### 5. Geocodificación (1 min)

```powershell
python -m app.cli --fichero ..\demo\errores\canarias_errores.json --geocodificar 3 --muestra 3
```

- El conversor usa Selenium sobre coordenadas-gps.com; los resultados quedan en
  caché y la segunda vez no se consulta la web.
- Si una dirección no se encuentra: coordenadas nulas con **aviso**, la carga sigue.

### 6. Cabeceras alternativas y ambigüedad (1 min)

```powershell
python -m app.cli --fichero ..\demo\valencia_headers_alternativos.csv
python -m app.cli --fichero ..\demo\ambigua.csv
python -m app.cli --fuente canarias --fichero ..\demo\ambigua.csv
```

- Detecta `valenciana` por la cabecera aunque los nombres de columna cambien.
- `ambigua.csv` encaja igual con varias fuentes: pide `--fuente`.

### 7. Resumen y tests (1 min)

```powershell
python -m app.cli --resumen --muestra 6
cd ..
python -m pytest -q
```

## Plan B

| Problema | Solución |
| --- | --- |
| `Wrapper de X no disponible` | Falta la terminal 1: `python -m app.servicios`. |
| Puerto ocupado | Quedan procesos de otra ejecución: cerrarlos o cambiar `WRAPPER_URLS` / `CONVERSOR_URL`. |
| La geocodificación no responde | Sin red o sin navegador: la carga sigue con avisos. Enseñar la caché. |
| `data/raw` vacío | Hacer la demo con `demo/errores/`. |
| Acentos raros en la consola | `chcp 65001`. |

## Preguntas que pueden caer

- **¿Por qué un wrapper por fuente?** Es la arquitectura del enunciado: el ETL
  solo habla JSON por HTTP y cada fuente puede cambiar de formato sin tocarlo.
- **¿Cómo evitáis duplicados?** Clave `(fuente, source_id)` con upsert entre
  cargas, y detección de repetidos y probables duplicados dentro de una carga.
- **¿Por qué `ni_centro` y no `id` en la C. Valenciana?** `id` es el número de
  fila de la exportación: cambia al reordenar.
- **¿Por qué se pierden entidades duplicadas?** El UML permite un ámbito por
  entidad; la repetición solo aporta otro ámbito y queda en el informe.
- **Aviso, reparado, error:** aviso = se carga con el dato dudoso anulado o
  conservado; reparado = se carga corregido; error = se descarta.
