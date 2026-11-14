"""Extractor de Catalunya (Registre d'ONGD). Mapping: docs/mappings/mapping_CAT.docx"""

from typing import Any

from ..report import PipelineReport
from . import comun
from .base import Extractor

AMBITO = "VOLUNTARIADO_Y_PARTICIPACION_COMUNITARIA"
PROVINCIAS_CAT = ("08", "17", "25", "43")

# E.descripción: dominio cerrado de 'naturalesa' con los espacios restaurados (reparación exacta).
NATURALESA = {
    "Associació": "Associació",
    "AssociacióEstatal": "Associació Estatal",
    "Cooperativa": "Cooperativa",
    "DelegacióAssociació": "Delegació Associació",
    "DelegacióAssociacióEstatal": "Delegació Associació Estatal",
    "DelegacióAutonòmica": "Delegació Autonòmica",
    "DelegacióFundació": "Delegació Fundació",
    "DelegacióFundacióNacional": "Delegació Fundació Nacional",
    "EntitatReligiosa": "Entitat Religiosa",
    "Federació": "Federació",
    "Fundació": "Fundació",
    "FundacióEstatal": "Fundació Estatal",
}


class CatalunyaExtractor(Extractor):
    fuente = "catalunya"

    def clave(self, registro):
        numero = comun.texto(registro.get("n_mero_registre"))
        return numero.replace(".", "") if numero else None  # '1.005' -> '1005'

    def extraer(self, registro: dict[str, Any], informe: PipelineReport) -> dict[str, Any] | None:
        source_id = self.clave(registro)
        inc = comun.Incidencias(informe, source_id)
        if not source_id:
            inc.error("source_id", "Registro sin n_mero_registre: no se puede identificar")
            return None

        # E.nombre (obligatorio)
        nombre = self._separar(registro.get("nom_de_l_entitat"), "nombre", inc)
        if not nombre:
            inc.error("nombre", "Registro sin nombre: se descarta")
            return None

        # E.dirección
        direccion = self._separar(registro.get("adre_a"), "direccion", inc, numeros=True)
        if not direccion:
            inc.aviso("direccion", "Sin dirección")

        # L.nombre, E.código_postal, L.código, P.código, P.nombre
        localidad_nombre, municipio_ine = self._municipio(registro.get("municipi"), inc)
        cp = self._codigo_postal(registro.get("codi_postal"), municipio_ine, inc)
        if comun.cp_valido(cp):
            provincia_codigo = cp[:2]
        elif municipio_ine:
            provincia_codigo = municipio_ine[:2]
        else:
            provincia_codigo = None
            inc.aviso("provincia", "No se puede determinar la provincia (sin CP válido ni municipio reconocido)")

        # E.descripción
        naturalesa = comun.texto(registro.get("naturalesa"))
        descripcion = NATURALESA.get(naturalesa or "") or (comun.separar_palabras(naturalesa) if naturalesa else None)

        # E.contacto
        tels = comun.telefonos([registro.get("tel_fon"), registro.get("tel_fon_m_bil")], inc)
        correo = comun.email(registro.get("correu_electr_nic"), inc)
        contacto = comun.unir_contacto([*tels, correo])

        # E.longitud, E.latitud: el origen no los tiene -> geocodificación
        latitud, longitud, cp_geo = comun.geolocalizar(inc, direccion, localidad_nombre, cp, provincia_codigo)
        if not cp and cp_geo:
            inc.aviso("codigo_postal", f"CP '{cp_geo}' obtenido por geocodificación")
            cp = cp_geo
            provincia_codigo = provincia_codigo or cp[:2]

        return comun.nueva_entidad(
            self.fuente, source_id, registro,
            nombre=nombre, ambito=AMBITO, direccion=direccion, codigo_postal=cp,
            latitud=latitud, longitud=longitud,
            descripcion=descripcion, contacto=contacto, url=comun.url(registro.get("web"), inc),
            localidad_nombre=localidad_nombre,
            provincia_nombre=comun.PROVINCIAS.get(provincia_codigo or ""),
        )

    @staticmethod
    def _separar(valor: Any, campo: str, inc: comun.Incidencias, numeros: bool = False) -> str | None:
        """Los textos de esta fuente llegan sin espacios: se separan de forma heurística (aviso)."""
        t = comun.texto(valor)
        if not t or " " in t:
            return t
        nuevo = comun.separar_palabras(t, numeros=numeros)
        if nuevo != t:
            inc.aviso(campo, f"Texto sin espacios '{t}': separación heurística -> '{nuevo}' (revisar)")
        return nuevo

    @staticmethod
    def _municipio(valor: Any, inc: comun.Incidencias) -> tuple[str | None, str | None]:
        """Restaura el nombre con la tabla de municipios del INE. Devuelve (nombre, codigo_ine)."""
        t = comun.texto(valor)
        if not t:
            inc.aviso("localidad", "Sin municipio")
            return None, None
        encontrado = comun.municipio_por_nombre(t, PROVINCIAS_CAT)
        if encontrado:
            codigo, oficial = encontrado
            if oficial != t:
                inc.reparado("localidad", f"Municipio '{t}' -> '{oficial}' (tabla INE)")
            return oficial, codigo
        if " " not in t and comun.esta_aplastado(t):
            nuevo = comun.separar_palabras(t)
            motivo = "no está en la tabla INE" if comun.hay_tabla_municipios() else "no hay tabla INE cargada"
            inc.aviso("localidad", f"Municipio sin espacios '{t}' ({motivo}): separación heurística -> '{nuevo}'")
            return nuevo, None
        return t, None

    @staticmethod
    def _codigo_postal(valor: Any, municipio_ine: str | None, inc: comun.Incidencias) -> str | None:
        cp = comun.codigo_postal(valor, inc)
        if not cp:
            if comun.texto(valor) is None:
                inc.aviso("codigo_postal", "Sin código postal")
            return None
        if not comun.cp_valido(cp):
            # Prefijo de provincia imposible (p. ej. '00800'): se corrige con la provincia del municipio.
            if municipio_ine:
                nuevo = municipio_ine[:2] + cp[2:]
                inc.reparado("codigo_postal", f"CP '{cp}' con provincia inexistente -> '{nuevo}' "
                                              f"(provincia del municipio)")
                return nuevo
            inc.aviso("codigo_postal", f"CP '{cp}' con provincia inexistente y municipio no reconocido: se descarta")
            return None
        if cp[:2] not in PROVINCIAS_CAT:
            inc.aviso("codigo_postal", f"CP '{cp}' fuera de Catalunya ({comun.PROVINCIAS[cp[:2]]}): "
                                       "entidad con sede fuera, se mantiene")
        elif municipio_ine and municipio_ine[:2] != cp[:2]:
            inc.aviso("codigo_postal", f"El CP '{cp}' no corresponde a la provincia del municipio")
        return cp
