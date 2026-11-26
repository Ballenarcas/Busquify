"""Limpieza, validación y reparación compartidas por los tres extractores.

Las severidades de las incidencias son:
  - error:    el registro no se puede usar y se descarta.
  - reparado: un valor estaba mal, se ha corregido y el registro se guarda.
  - aviso:    el registro se guarda tal cual, pero falta algo o hay algo sospechoso.
"""

import csv
import json
import re
import unicodedata
from functools import lru_cache
from typing import Any

from ...config import DATA_DIR
from ..report import PipelineReport

# Valores que las fuentes usan para decir "no hay dato".
NULOS = {"", "_U", "N/A", "NA", "NULL", "NONE", "NAN", "-", "--"}

# Tabla de provincias del INE. P.nombre se toma siempre de aquí para que sea igual en todas las fuentes.
PROVINCIAS = {
    "01": "Araba/Álava", "02": "Albacete", "03": "Alicante/Alacant", "04": "Almería", "05": "Ávila",
    "06": "Badajoz", "07": "Illes Balears", "08": "Barcelona", "09": "Burgos", "10": "Cáceres",
    "11": "Cádiz", "12": "Castellón/Castelló", "13": "Ciudad Real", "14": "Córdoba", "15": "A Coruña",
    "16": "Cuenca", "17": "Girona", "18": "Granada", "19": "Guadalajara", "20": "Gipuzkoa",
    "21": "Huelva", "22": "Huesca", "23": "Jaén", "24": "León", "25": "Lleida", "26": "La Rioja",
    "27": "Lugo", "28": "Madrid", "29": "Málaga", "30": "Murcia", "31": "Navarra", "32": "Ourense",
    "33": "Asturias", "34": "Palencia", "35": "Las Palmas", "36": "Pontevedra", "37": "Salamanca",
    "38": "Santa Cruz de Tenerife", "39": "Cantabria", "40": "Segovia", "41": "Sevilla", "42": "Soria",
    "43": "Tarragona", "44": "Teruel", "45": "Toledo", "46": "Valencia/València", "47": "Valladolid",
    "48": "Bizkaia", "49": "Zamora", "50": "Zaragoza", "51": "Ceuta", "52": "Melilla",
}

AMBITOS = (
    "MAYORES", "DISCAPACIDAD", "SALUD_MENTAL", "INFANCIA_Y_JUVENTUD", "MUJER", "MIGRACION",
    "INCLUSION_SOCIAL", "EDUCACION_Y_FORMACION", "EMPLEO_E_INSERCION_LABORAL",
    "SALUD_Y_ATENCION_SOCIOSANITARIA", "VOLUNTARIADO_Y_PARTICIPACION_COMUNITARIA",
    "CULTURA_Y_DESARROLLO_COMUNITARIO",
)


# ---------------------------------------------------------------------------
# Incidencias de un registro
# ---------------------------------------------------------------------------
class Incidencias:
    """Atajo para añadir incidencias de UN registro al informe de la carga."""

    def __init__(self, informe: PipelineReport, source_id: str | None) -> None:
        self.informe = informe
        self.source_id = source_id

    def error(self, campo: str, mensaje: str) -> None:
        self.informe.add(mensaje=mensaje, severidad="error", source_id=self.source_id, campo=campo)

    def aviso(self, campo: str, mensaje: str) -> None:
        self.informe.add(mensaje=mensaje, severidad="aviso", source_id=self.source_id, campo=campo)

    def reparado(self, campo: str, mensaje: str) -> None:
        self.informe.add(mensaje=mensaje, severidad="reparado", source_id=self.source_id, campo=campo)


def nueva_entidad(fuente: str, source_id: str, registro: Any, **valores: Any) -> dict[str, Any]:
    """Diccionario con TODAS las claves que espera el loader (las no indicadas quedan a None).

    No lleva códigos: cod_entidad, el de la localidad y el de la provincia los genera el almacén.
    La localidad y la provincia se pasan por NOMBRE y el loader las busca o las crea.
    """
    entidad = {
        "fuente": fuente, "source_id": source_id, "nombre": None,
        "ambito": None, "direccion": None, "codigo_postal": None, "longitud": None, "latitud": None,
        "descripcion": None, "contacto": None, "url": None,
        "localidad_nombre": None, "provincia_nombre": None,
    }
    entidad.update(valores)
    entidad["datos_origen"] = json.dumps(registro, ensure_ascii=False, default=str)
    return entidad


# ---------------------------------------------------------------------------
# Texto
# ---------------------------------------------------------------------------
def texto(valor: Any) -> str | None:
    """Trim + colapsar espacios. Devuelve None para los valores que significan 'sin dato'."""
    if valor is None:
        return None
    t = re.sub(r"\s+", " ", str(valor)).strip()
    return None if t.upper() in NULOS else t


def sin_tildes(valor: str) -> str:
    """Quita tildes y colapsa espacios, conservando mayúsculas y signos."""
    t = unicodedata.normalize("NFKD", valor)
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", t).strip()


def clave(valor: str) -> str:
    """Forma de comparación: sin tildes, sin espacios ni signos, en minúsculas."""
    t = unicodedata.normalize("NFKD", valor)
    t = "".join(c for c in t if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9]", "", t)


def esta_aplastado(t: str) -> bool:
    """True si el texto ha perdido los espacios (p. ej. 'SantCugatdelVallès')."""
    return " " not in t and bool(re.search(r"[a-zß-öø-ÿ][A-ZÀ-ÖØ-Þ]", t))


# Palabras que acaban en 'de'/'del' de verdad: no se les separa la preposición.
NO_PREPOSICION = {"alcalde", "verde", "conde", "valverde", "molde", "tarde", "humilde", "mendel",
                  "candela", "adela"}
PREPOSICIONES = {"de": "de", "del": "del", "dels": "dels", "dela": "de la", "deles": "de les"}


def separar_palabras(t: str, numeros: bool = False, preposiciones: bool = False) -> str:
    """Reinserta espacios: minúscula→Mayúscula, tras ',' y ';' y, si numeros=True, entre letras y dígitos.

    Heurística: 'AccióSolidàriaIgman' -> 'Acció Solidària Igman'. Por defecto no separa
    preposiciones en minúscula ('SolidàriadelVallès' -> 'Solidàriadel Vallès'); con
    preposiciones=True (direcciones) separa 'de', 'del' y 'dels' pegados a la palabra anterior
    cuando les sigue una mayúscula ('TravesseradeGràcia' -> 'Travessera de Gràcia').
    """
    if preposiciones:
        t = separar_palabras(t, numeros)
        return re.sub(r"\b(\w{3,}?)(deles|dela|dels|del|de) (?=[A-ZÀ-Ý])",
                      lambda m: m.group(0) if m.group(1).lower() + m.group(2) in NO_PREPOSICION
                      else f"{m.group(1)} {PREPOSICIONES[m.group(2)]} ", t)
    salida = []
    for i, c in enumerate(t):
        if i:
            p = t[i - 1]
            if (
                (p.islower() and c.isupper())
                or (p in ",;" and c != " ")
                or (numeros and p.isalpha() and c.isdigit())
                or (numeros and p.isdigit() and c.isupper())
            ):
                salida.append(" ")
        salida.append(c)
    return re.sub(r"\s+", " ", "".join(salida)).strip()


def reordenar_articulo(nombre: str) -> str:
    """Formato INE con artículo pospuesto -> natural.

    'Palmas de Gran Canaria (Las)' / 'Palmas de Gran Canaria, Las' -> 'Las Palmas de Gran Canaria'
    'Hospitalet de Llobregat, L'' -> 'L'Hospitalet de Llobregat'
    """
    m = re.fullmatch(r"(.+?)\s*(?:\((\w+'?)\)|,\s*(\w+'?))", nombre.strip())
    if not m:
        return nombre
    base, articulo = m.group(1), m.group(2) or m.group(3)
    return f"{articulo}{base}" if articulo.endswith("'") else f"{articulo} {base}"


# ---------------------------------------------------------------------------
# Municipios del INE (tabla de referencia opcional: data/ref/municipios.csv)
# ---------------------------------------------------------------------------
RUTA_MUNICIPIOS = DATA_DIR / "ref" / "municipios.csv"


@lru_cache
def _municipios() -> tuple[dict[str, str], dict[str, str]]:
    """Devuelve (codigo_ine -> nombre, clave(nombre) -> codigo_ine).

    Acepta el CSV exportado de la "Relación de municipios y códigos por provincias" del INE
    (columnas CPRO, CMUN, NOMBRE) o un CSV con columnas codigo,nombre.
    Si el fichero no existe, las tablas quedan vacías y las reparaciones que dependen de ellas
    se informan como aviso.
    """
    por_codigo: dict[str, str] = {}
    por_clave: dict[str, str] = {}
    if not RUTA_MUNICIPIOS.is_file():
        return por_codigo, por_clave
    contenido = RUTA_MUNICIPIOS.read_text(encoding="utf-8-sig")
    dialecto = csv.Sniffer().sniff(contenido[:2048], delimiters=",;\t")
    for fila in csv.DictReader(contenido.splitlines(), dialect=dialecto):
        fila = {k.strip().upper(): (v or "").strip() for k, v in fila.items() if k}
        if "CPRO" in fila and "CMUN" in fila:
            codigo = fila["CPRO"].zfill(2) + fila["CMUN"].zfill(3)
        else:
            codigo = fila.get("CODIGO", "").zfill(5)
        original = fila.get("NOMBRE", "")
        nombre = reordenar_articulo(original)
        if codigo.strip("0") and nombre:
            por_codigo[codigo] = nombre
            por_clave.setdefault(clave(nombre), codigo)
            # Forma con artículo pospuesto ('Prat de Llobregat, El' / 'PratdeLlobregat(El)').
            por_clave.setdefault(clave(original), codigo)
            # Nombres bilingües 'Alicante/Alacant': también se busca por cada mitad.
            for parte in nombre.split("/"):
                por_clave.setdefault(clave(parte), codigo)
    return por_codigo, por_clave


def hay_tabla_municipios() -> bool:
    return bool(_municipios()[0])


def municipio_por_codigo(codigo: str | None) -> str | None:
    return _municipios()[0].get(codigo or "")


def municipio_por_nombre(nombre: str | None, provincias: tuple[str, ...] = ()) -> tuple[str, str] | None:
    """Busca un municipio ignorando espacios, tildes y mayúsculas. Devuelve (codigo_ine, nombre_oficial)."""
    if not nombre:
        return None
    por_codigo, por_clave = _municipios()
    codigo = por_clave.get(clave(nombre))
    if codigo and (not provincias or codigo[:2] in provincias):
        return codigo, por_codigo[codigo]
    return None


# ---------------------------------------------------------------------------
# Código postal
# ---------------------------------------------------------------------------
def codigo_postal(valor: Any, inc: Incidencias) -> str | None:
    """Valida el formato. 4 dígitos -> se completa con un 0 (reparado). Otro formato -> aviso y nulo.

    No comprueba la provincia: eso depende de la fuente y lo hace cada extractor.
    """
    cp = texto(valor)
    if cp is None:
        return None
    digitos = re.sub(r"\s", "", cp)
    if re.fullmatch(r"\d{4}", digitos):
        inc.reparado("codigo_postal", f"CP de 4 dígitos '{cp}' completado a '0{digitos}'")
        digitos = "0" + digitos
    if not re.fullmatch(r"\d{5}", digitos):
        inc.aviso("codigo_postal", f"CP con formato inválido '{cp}': se descarta")
        return None
    return digitos


def cp_valido(cp: str | None) -> bool:
    return bool(cp) and cp[:2] in PROVINCIAS


# ---------------------------------------------------------------------------
# Teléfonos
# ---------------------------------------------------------------------------
def telefonos(valores: list[Any], inc: Incidencias) -> list[str]:
    """Separa, limpia y valida teléfonos españoles (9 dígitos que empiezan por 6, 7, 8 o 9).

    Acepta prefijos '(34)', '+34' y '0034', y varios números en un campo separados por
    salto de línea, '/', ';' o ',' o pegados (18 dígitos = 2 números).
    Los que no son válidos se descartan con un aviso.
    """
    validos: list[str] = []
    for valor in valores:
        valor = texto(valor) if not isinstance(valor, str) else valor
        if not valor or valor.strip().upper() in NULOS:
            continue
        for parte in re.split(r"[\n/;,]+", valor):
            # Extensión de centralita: '932065910 Ext187' / '932065910(187)' -> se guarda el número.
            sin_ext = re.sub(r"(?i)\s*(?:ext\.?|extensi[oó]n)\s*\d+\s*$|(?<=\d{9})\s*\(\d{1,4}\)\s*$", "", parte)
            if sin_ext != parte:
                inc.reparado("contacto", f"Teléfono con extensión '{parte.strip()}': se guarda '{sin_ext.strip()}'")
            digitos = re.sub(r"\D", "", sin_ext)
            if not digitos:
                continue
            digitos = re.sub(r"^(0034|34)+(?=\d{9}$)", "", digitos)  # '(34)+34650393946' -> '650393946'
            trozos = [digitos[i:i + 9] for i in range(0, 18, 9)] if len(digitos) == 18 else [digitos]
            for t in trozos:
                if re.fullmatch(r"[6789]\d{8}", t):
                    if t not in validos:
                        validos.append(t)
                else:
                    inc.aviso("contacto", f"Teléfono no válido '{parte.strip()}': se descarta")
    return validos


# ---------------------------------------------------------------------------
# Email y URL
# ---------------------------------------------------------------------------
TLDS = ("info", "com", "org", "cat", "net", "edu", "gob", "coop", "ong", "es", "eu", "fr")
# \w admite letras con tilde: 'registro@aigües.es' es un dominio internacionalizado válido.
_RE_EMAIL = re.compile(r"[\w.%+'-]+@[\w-]+(\.[\w-]+)*\.[a-z]{2,}", re.I)


def poner_punto_tld(host: str) -> str:
    """'gmailcom' -> 'gmail.com'. Si el host ya tiene punto o no termina en un TLD conocido, no lo toca."""
    if "." in host:
        return host
    for tld in TLDS:
        if host.lower().endswith(tld) and len(host) > len(tld):
            return f"{host[:-len(tld)]}.{tld}"
    return host


def separar_emails(e: str) -> list[str]:
    """Varios emails en un campo: separados por '/', ';', ',' o espacio, o pegados tras un dominio con punto.

    'a@oliva.esmp@oliva.es' -> ['a@oliva.es', 'mp@oliva.es']. Si el dominio pegado no tiene punto
    ('x@yahooesy@yahoo.es') no se sabe dónde cortar y se deja entero (se informará como no válido).
    """
    partes = [p for p in re.split(r"[/;\s]+|,(?=[^@]*@)", e) if p]
    if not all("@" in p for p in partes):
        partes = [re.sub(r"\s+", "", e)]  # 'INFO@VINAROS. ORG' es UN email con espacios sobrantes
    resultado = []
    for p in partes:
        while p.count("@") > 1:
            m = re.match(rf"[^@]+@[\w-]+(?:\.[\w-]+)*?\.(?:{'|'.join(TLDS)})(?=[\w.'-]+@)", p)
            if not m:
                break
            resultado.append(m.group(0))
            p = p[m.end():].lstrip(".")
        resultado.append(p)
    return resultado


def email(valor: Any, inc: Incidencias, relleno: tuple[str, ...] = ()) -> str | None:
    """Valida el email (o los emails, unidos con ' / '). Repara el punto del dominio. El relleno pasa a nulo."""
    e = texto(valor)
    if e is None:
        return None
    partes = separar_emails(e.strip().lower())
    if len(partes) > 1:
        inc.reparado("contacto", f"Varios emails en el mismo campo '{e}': se separan -> {partes}")
        validos = [v for v in (_un_email(p, inc, relleno) for p in partes) if v]
        return " / ".join(dict.fromkeys(validos)) or None
    return _un_email(e, inc, relleno)


def _un_email(e: str, inc: Incidencias, relleno: tuple[str, ...]) -> str | None:
    e = e.replace(" ", "").lower()
    # Nota entre paréntesis pegada al email: 'juliamargarita@yahooes(personal)' -> se quita la nota.
    nota = re.search(r"\(([^)]*)\)", e)
    if nota:
        limpio = re.sub(r"\([^)]*\)", "", e)
        inc.reparado("contacto", f"Email con la nota '({nota.group(1)})' pegada: se quita -> '{limpio}'")
        e = limpio
    if e in relleno:
        inc.aviso("contacto", f"Email genérico de relleno '{e}': se descarta")
        return None
    if "@" in e:
        usuario, _, dominio = e.partition("@")
        reparado = poner_punto_tld(re.sub(r"[,;]+", ".", dominio))  # 'hotmail,com' / 'gmailcom' -> '.com'
        if reparado != dominio:
            inc.reparado("contacto", f"Email sin punto en el dominio '{e}' -> '{usuario}@{reparado}'")
            e = f"{usuario}@{reparado}"
    if not _RE_EMAIL.fullmatch(e):
        inc.aviso("contacto", f"Email no válido '{e}': se descarta")
        return None
    return e


def url(valor: Any, inc: Incidencias) -> str | None:
    """Normaliza la URL: añade https:// si falta, reinserta el punto del TLD y el de 'www.'.

    Añadir el esquema es una normalización (sin incidencia); tocar el host es una reparación.
    """
    u = texto(valor)
    if u is None:
        return None
    u = u.replace(" ", "")
    # Un perfil de red social en vez de web: 'http://@teixpetaniloyant(Instagram)'.
    if m := re.fullmatch(r"(?:https?://)?@([\w.]+)\((instagram|twitter|x)\)", u, re.I):
        red = "x.com" if m.group(2).lower() in ("twitter", "x") else "instagram.com"
        resultado = f"https://www.{red}/{m.group(1)}"
        inc.reparado("url", f"Perfil de {m.group(2)} '{u}' -> '{resultado}'")
        return resultado
    esquema, separador, resto = u.partition("://")
    if not separador:
        esquema, resto = "https", u
    # Esquema repetido: 'http://https://wwwisilcat' -> se queda el último ('https').
    esquema_repetido = False
    while m := re.match(r"(https?)://", resto, re.I):
        esquema, resto, esquema_repetido = m.group(1), resto[m.end():], True
    host, _, ruta = resto.rstrip("/").partition("/")
    nuevo_host = re.sub(r"^www(?!\.)", "www.", poner_punto_tld(host.lower()))
    resultado = f"{esquema.lower()}://{nuevo_host}" + (f"/{ruta}" if ruta else "")
    motivos = (["esquema repetido"] if esquema_repetido else []) + \
              (["puntos perdidos"] if nuevo_host != host.lower() else [])
    if motivos and "." in nuevo_host:
        inc.reparado("url", f"URL con {' y '.join(motivos)} '{u}' -> '{resultado}'")
    if "." not in nuevo_host:
        inc.aviso("url", f"URL no válida '{u}': se descarta")
        return None
    return resultado


def unir_contacto(partes: list[str | None]) -> str | None:
    vistos = [p for i, p in enumerate(partes) if p and p not in partes[:i]]
    return " / ".join(vistos) or None


# ---------------------------------------------------------------------------
# Números y coordenadas
# ---------------------------------------------------------------------------
def numero(valor: Any) -> float | None:
    t = texto(valor)
    if t is None:
        return None
    try:
        return float(t.replace(" ", "").replace(",", "."))
    except ValueError:
        return None


def calle_para_geocodificar(direccion: str | None) -> str | None:
    """Vía + número, sin piso ni puerta (lo que entiende la web de geocodificación).

    'Calle Lomo La Plana, 28, 2º B' -> 'Calle Lomo La Plana 28'
    'Travessera de Gràcia, 84baixos' -> 'Travessera de Gràcia 84'
    'Carrer Centre 10àtic 1a' -> 'Carrer Centre 10'
    """
    if not direccion:
        return None
    partes = [p.strip() for p in direccion.split(",") if p.strip()]
    if not partes:
        return None
    if len(partes) > 1 and re.match(r"\d", partes[1]) and not re.search(r"\d\w*$", partes[0]):
        return f"{partes[0]} {re.match(r'[\d\-]+', partes[1]).group(0)}"
    # Número dentro de la misma parte: se corta lo que va detrás (piso, puerta, 'baixos'...).
    m = re.match(r"(.*?[^\W\d_][^,]*?)\s+(\d+(?:-\d+)?)(?!\s+(?:de|del|d')\s)(?:\D.*)?$", partes[0])
    if m and re.search(r"[^\W\d_]{3,}", m.group(1)):
        return f"{m.group(1)} {m.group(2)}"
    return partes[0]


def geolocalizar(inc: "Incidencias", direccion: str | None, municipio: str | None, cp: str | None,
                 provincia_codigo: str | None) -> tuple[float | None, float | None, str | None]:
    """Coordenadas de una entidad sin ellas en el origen (CAN, CAT). Devuelve (latitud, longitud, cp_obtenido).

    El CP obtenido es el del portal en CartoCiudad, y solo si se ha encontrado la dirección: el de
    una búsqueda por municipio es el de su centro.
    """
    from ...geo.geocoder import get_geocodificador

    resultado = get_geocodificador().buscar(
        calle_para_geocodificar(direccion), municipio, cp,
        PROVINCIAS.get(provincia_codigo or ""), provincia_codigo,
    )
    if resultado is None:
        inc.aviso("coordenadas", "No se ha podido geocodificar la dirección ni el municipio: sin coordenadas")
        return None, None, None
    if resultado.nota:
        inc.aviso("coordenadas", resultado.nota)
    if resultado.precision == "municipio":
        inc.aviso("coordenadas", f"Dirección no encontrada: coordenadas aproximadas del municipio '{municipio}'")
        return resultado.latitud, resultado.longitud, None
    return resultado.latitud, resultado.longitud, resultado.codigo_postal


def comprobar_codigo_postal(inc: "Incidencias", cp_origen: str | None, cp_coordenadas: str | None) -> str | None:
    """CP final de una entidad: el del origen se contrasta con el de CartoCiudad para la dirección.

    El de CartoCiudad (callejero oficial del IGN) siempre manda: si no coincide, el del origen se
    considera erróneo y se sustituye (reparado). Sin CP de CartoCiudad se mantiene el del origen.
    """
    if not cp_coordenadas:
        return cp_origen
    if not cp_origen:
        inc.aviso("codigo_postal", f"CP '{cp_coordenadas}' obtenido de CartoCiudad para la dirección")
        return cp_coordenadas
    if cp_origen != cp_coordenadas:
        inc.reparado("codigo_postal", f"CP '{cp_origen}' no coincide con el de la dirección en CartoCiudad: "
                                      f"se corrige a '{cp_coordenadas}'")
        return cp_coordenadas
    return cp_origen


def codigo_postal_por_coordenadas(inc: "Incidencias", latitud: float | None, longitud: float | None,
                                  provincia_codigo: str | None) -> str | None:
    """CP de una entidad que trae coordenadas pero no CP (CV): geocodificación inversa con
    gps-coordinates.net. Se descarta si no es de la provincia del registro."""
    from ...geo.geocoder import get_geocodificador

    if latitud is None or longitud is None:
        return None
    cp = get_geocodificador().codigo_postal_inverso(latitud, longitud)
    if not cp:
        inc.aviso("codigo_postal", "Sin CP: la geocodificación inversa no lo ha encontrado")
        return None
    if provincia_codigo and cp[:2] != provincia_codigo:
        inc.aviso("codigo_postal", f"La geocodificación inversa devuelve el CP '{cp}', de otra provincia: se descarta")
        return None
    inc.aviso("codigo_postal", f"CP '{cp}' obtenido por geocodificación inversa de las coordenadas")
    return cp


def en_rango(lat: float | None, lon: float | None, caja: tuple[float, float, float, float]) -> bool:
    """caja = (lat_min, lat_max, lon_min, lon_max)."""
    if lat is None or lon is None:
        return False
    lat_min, lat_max, lon_min, lon_max = caja
    return lat_min <= lat <= lat_max and lon_min <= lon <= lon_max
