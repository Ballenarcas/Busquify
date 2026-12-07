"""Correcciones de la entrega 1: R5 (rechazar si falta un criterio de búsqueda), reparaciones que
antes se informaban como avisos (CV3, CV4, CAN6) y motivo de los duplicados de Canarias (G7).

Se usa el caso de uso con puertos falsos: sin red, sin wrappers HTTP y sin base de datos.
"""

from app.aplicacion.cargar import cargar_fuente
from app.aplicacion.puertos import Coordenadas


class Origen:
    def __init__(self, registros):
        self._registros = registros

    def registros(self, fuente, fichero=None):
        return [dict(r) for r in self._registros]


class Almacen:
    def __init__(self):
        self.guardadas = []

    def iniciar_carga(self, fuente, fichero):
        return 1

    def guardar_entidad(self, entidad):
        self.guardadas.append(entidad)
        return entidad["source_id"]

    def deshacer(self):
        pass

    def terminar_carga(self, ejecucion_id, informe, estado):
        pass


class Conversor:
    """UTM -> WGS84 aproximado para la CV y CP por provincia; sin_cp/sin_coordenadas simulan fallos."""

    def __init__(self, cp="46001", coordenadas=(39.13, -0.78)):
        self.cp, self.coordenadas = cp, coordenadas

    def utm_a_wgs84(self, x, y, huso):
        return self.coordenadas

    def geocodificar(self, calle, municipio, cp, provincia, provincia_codigo):
        if not self.coordenadas:
            return None
        return Coordenadas(*self.coordenadas, self.cp, "direccion")

    def codigo_postal(self, latitud, longitud):
        return self.cp


def cv(**cambios):
    registro = {
        "WKT": "POINT (691303 4333847)", "id": "66", "tipo_centro": "HOGARES Y CLUBS PARA PERSONAS MAYORES",
        "nombre": "CLUB DE CONVIVENCIA DE TERCERA EDAD BICORP", "entidad": "AYUNTAMIENTO DE BICORP",
        "domici": "SAN ANTONIO, 20", "cod_ine_mun": "46071", "provincia": "València/Valencia",
        "municipio": "Bicorp", "sector": "PERSONAS MAYORES", "email": "", "telefono": "962269110",
        "x_25830": "691303", "y_25830": "4333847",
    }
    registro.update(cambios)
    return registro


def cargar(fuente, registros, conversor):
    almacen = Almacen()
    informe = cargar_fuente(fuente, None, origen=Origen(registros), almacen=almacen, conversor=conversor)
    return informe, almacen


def de(informe, source_id):
    return [(i.severidad, i.campo) for i in informe.incidencias if i.source_id == source_id]


# ------------------------------------------------------------------ R5 / G16
def test_sin_codigo_postal_se_rechaza() -> None:
    informe, almacen = cargar("valenciana", [cv()], Conversor(cp=None))
    assert (informe.correctos, informe.erroneos, almacen.guardadas) == (0, 1, [])
    assert ("error", "codigo_postal") in de(informe, "66")


def test_sin_coordenadas_se_rechaza() -> None:
    # Coordenadas imposibles (9999999) y la dirección tampoco se encuentra.
    conversor = Conversor()
    conversor.utm_a_wgs84 = lambda x, y, huso: (25.28, 87.0)  # fuera de la Comunitat
    conversor.geocodificar = lambda *a: None
    informe, almacen = cargar("valenciana", [cv(x_25830="9999999", y_25830="9999999")], conversor)
    assert informe.erroneos == 1 and not almacen.guardadas
    assert ("error", "coordenadas") in de(informe, "66")


def test_con_todos_los_criterios_se_inserta() -> None:
    informe, almacen = cargar("valenciana", [cv()], Conversor())
    assert (informe.correctos, informe.erroneos) == (1, 0)
    e = almacen.guardadas[0]
    assert all(e[c] for c in ("codigo_postal", "localidad_nombre", "provincia_nombre", "ambito", "latitud", "longitud"))


def test_sin_exigir_criterios_se_inserta_con_aviso() -> None:
    almacen = Almacen()
    informe = cargar_fuente("valenciana", None, origen=Origen([cv()]), almacen=almacen,
                            conversor=Conversor(cp=None), exigir_criterios=False)
    assert informe.correctos == 1 and almacen.guardadas[0]["codigo_postal"] is None


# ------------------------------------------------------------------ CV3 / CV4
def test_coma_decimal_en_utm_es_reparacion() -> None:
    informe, almacen = cargar("valenciana", [cv(y_25830="4333847,00")], Conversor())
    assert ("reparado", "coordenadas") in de(informe, "66")
    assert informe.reparados == 1 and almacen.guardadas


def test_provincia_incoherente_con_ine_es_reparacion() -> None:
    registro = cv(id="207", cod_ine_mun="03063", municipio="Dénia", nombre="T.A.P.I.S. DE DENIA")
    informe, almacen = cargar("valenciana", [registro], Conversor(cp="03700", coordenadas=(38.83, 0.10)))
    assert ("reparado", "provincia") in de(informe, "207")
    assert almacen.guardadas[0]["provincia_nombre"].startswith("Alicante")


# ------------------------------------------------------------------ CAN6 / G7
# Canarias no trae coordenadas: el extractor se las pide al conversor.
TENERIFE = Conversor(cp="38008", coordenadas=(28.47, -16.27))


def can(**cambios):
    registro = {
        "numero_registro": "ERE2021TF00137", "denominacion": "Asociación Asmite",
        "area_id": "05", "area_nombre": "Mujer", "direccion_tipo_via": "Calle",
        "direccion_nombre_via": "Hero", "direccion_numero": "19",
        "direccion_municipio_id": "38038", "direccion_municipio_nombre": "Santa Cruz de Tenerife",
        "direccion_provincia_id": "38", "telefono_1": "922579403",
    }
    registro.update(cambios)
    return registro


def test_municipio_de_otra_provincia_es_reparacion() -> None:
    informe, almacen = cargar("canarias", [can(direccion_municipio_id="35030")], TENERIFE)
    assert ("reparado", "provincia") in de(informe, "ERE2021TF00137")
    assert almacen.guardadas[0]["provincia_nombre"] == "Santa Cruz de Tenerife"


def test_filas_identicas_son_duplicado() -> None:
    informe, almacen = cargar("canarias", [can(), can()], TENERIFE)
    duplicado = [i for i in informe.incidencias if i.campo == "duplicado"]
    assert len(duplicado) == 1 and duplicado[0].mensaje.startswith("Duplicado")
    assert (informe.duplicados, len(almacen.guardadas)) == (1, 1)
