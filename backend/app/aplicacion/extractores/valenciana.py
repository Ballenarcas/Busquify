"""Extractor de la Comunitat Valenciana (Centros inclusivos). Mapping: docs/mappings/mapping_CV.docx"""

import re
from typing import Any

from ...dominio import normalizacion as comun
from ...dominio.informe import PipelineReport
from .base import Extractor

# E.ambito según sector.
AMBITO_POR_SECTOR = {
    "PERSONAS MAYORES": "MAYORES",
    "PERSONAS CON DISCAPACIDAD": "DISCAPACIDAD",
    "PERSONAS CON ENFERMEDAD MENTAL": "SALUD_MENTAL",
    "POBLACION EN GENERAL Y COLECTIVOS SOCIALMENTE DESFAVORECIDOS": "INCLUSION_SOCIAL",
    "PERSONAS MIGRANTES": "MIGRACION",
    "INFANCIA": "INFANCIA_Y_JUVENTUD",
    "MUJERES": "MUJER",
}
AMBITO_POR_DEFECTO = "INCLUSION_SOCIAL"

# Excepciones: tipo_centro es más específico que sector y prevalece.
AMBITO_POR_TIPO_CENTRO = {
    "TALLER PRELABORAL DE INSERCION SOCIAL": "EMPLEO_E_INSERCION_LABORAL",
    "CENTROS SOCIALES": "CULTURA_Y_DESARROLLO_COMUNITARIO",
    "CLUBS DE CONVIVENCIA": "CULTURA_Y_DESARROLLO_COMUNITARIO",
    "HOGARES Y CLUBS PARA PERSONAS MAYORES": "MAYORES",
    "CENTRO ESPECIFICO PARA ENFERMOS MENTALES CRONICOS (CEEM)": "SALUD_MENTAL",
}

PROVINCIAS_CV = ("03", "12", "46")
# Nombres con los que la columna 'provincia' puede referirse a cada código.
NOMBRES_PROVINCIA = {"03": ("alicante", "alacant"), "12": ("castellon", "castello"), "46": ("valencia",)}
# Caja aproximada de la Comunitat: (lat_min, lat_max, lon_min, lon_max).
CAJA_CV = (37.8, 40.8, -1.6, 0.7)
EMAILS_RELLENO = ("zero@gva.es",)


def _norm(valor: str | None) -> str:
    """Mayúsculas sin tildes para comparar categorías."""
    if not valor:
        return ""
    return comun.sin_tildes(valor).upper()


class ValencianaExtractor(Extractor):
    fuente = "valenciana"

    def clave(self, registro):
        return comun.texto(registro.get("id"))

    def extraer(self, registro: dict[str, Any], informe: PipelineReport) -> dict[str, Any] | None:
        source_id = self.clave(registro)
        inc = comun.Incidencias(informe, source_id)
        if not source_id:
            inc.error("source_id", "Registro sin 'id': no se puede identificar")
            return None

        # E.nombre (obligatorio)
        nombre = comun.texto(registro.get("nombre"))
        if not nombre:
            inc.error("nombre", "Registro sin nombre: se descarta")
            return None

        # L.código, P.código, P.nombre
        cod_ine = comun.texto(registro.get("cod_ine_mun"))
        if cod_ine and cod_ine.isdigit() and len(cod_ine) < 5:
            inc.reparado("localidad", f"Código INE '{cod_ine}' completado a 5 dígitos")
            cod_ine = cod_ine.zfill(5)
        if not cod_ine or not re.fullmatch(r"\d{5}", cod_ine):
            inc.error("localidad", f"Código INE de municipio inválido '{cod_ine}'")
            return None
        provincia_codigo = cod_ine[:2]
        if provincia_codigo not in PROVINCIAS_CV:
            inc.error("provincia", f"El municipio {cod_ine} no pertenece a la Comunitat Valenciana")
            return None
        provincia_texto = comun.clave(registro.get("provincia") or "")
        if provincia_texto and not any(n in provincia_texto for n in NOMBRES_PROVINCIA[provincia_codigo]):
            inc.reparado("provincia", f"La provincia '{registro.get('provincia')}' no coincide con el "
                                      f"código INE {cod_ine}: se corrige a {comun.PROVINCIAS[provincia_codigo]} "
                                      f"(provincia del código INE)")

        # E.ambito
        ambito = self._ambito(registro, inc)

        # E.dirección
        direccion = comun.texto(registro.get("domici"))
        if not direccion:
            inc.aviso("direccion", "Sin dirección")

        # E.longitud / E.latitud
        latitud, longitud = self._coordenadas(registro, inc)
        localidad_nombre = comun.municipio_por_codigo(cod_ine) or comun.texto(registro.get("municipio"))
        if latitud is None:
            # Coordenadas ausentes o imposibles (p. ej. 9999999): se geocodifica la dirección, como en CAN/CAT.
            latitud, longitud, cp = self.geolocalizar(inc, direccion, localidad_nombre, None, provincia_codigo)
            if latitud is not None:
                inc.reparado("coordenadas", "Coordenadas obtenidas geocodificando la dirección")
            if cp:
                inc.aviso("codigo_postal", f"CP '{cp}' obtenido por geocodificación de la dirección")
        else:
            # E.código_postal: el origen no lo tiene -> geocodificación inversa de las coordenadas
            cp = self.codigo_postal_por_coordenadas(inc, latitud, longitud, provincia_codigo)
            if not cp and direccion:
                # La inversa no da CP en ese punto (p. ej. una carretera): se busca la dirección y se
                # toma el CP de su portal. Las coordenadas del origen no se cambian.
                _, _, cp = self.geolocalizar(comun.Incidencias(PipelineReport(self.fuente, ""), None),
                                             direccion, localidad_nombre, None, provincia_codigo)
                if cp:
                    inc.aviso("codigo_postal", f"CP '{cp}' obtenido geocodificando la dirección")

        # E.descripción
        tipo = comun.texto(registro.get("tipo_centro"))
        titular = comun.texto(registro.get("entidad"))
        descripcion = ". ".join(p for p in (tipo, f"Titular: {titular}" if titular else None) if p) or None

        # E.contacto
        tels = comun.telefonos([registro.get("telefono")], inc)
        correo = comun.email(registro.get("email"), inc, relleno=EMAILS_RELLENO)
        contacto = comun.unir_contacto([*tels, correo])

        return comun.nueva_entidad(
            self.fuente, source_id, registro,
            nombre=nombre, ambito=ambito, direccion=direccion,
            codigo_postal=cp,
            latitud=latitud, longitud=longitud, descripcion=descripcion, contacto=contacto, url=None,
            # L.nombre: nombre oficial del INE por código (igual en todas las fuentes); si no, el del origen.
            localidad_nombre=localidad_nombre,
            provincia_nombre=comun.PROVINCIAS[provincia_codigo],
        )

    @staticmethod
    def _ambito(registro: dict[str, Any], inc: comun.Incidencias) -> str:
        sector = _norm(registro.get("sector"))
        tipo = _norm(registro.get("tipo_centro"))
        por_sector = AMBITO_POR_SECTOR.get(sector)
        por_tipo = AMBITO_POR_TIPO_CENTRO.get(tipo)

        # Las excepciones de CULTURA y EMPLEO solo aplican a 'población en general'.
        if por_tipo in ("CULTURA_Y_DESARROLLO_COMUNITARIO", "EMPLEO_E_INSERCION_LABORAL"):
            return por_tipo if por_sector in (None, "INCLUSION_SOCIAL") else por_sector
        # Tipo de centro que contradice al sector (p. ej. club de mayores con sector discapacidad).
        if por_tipo and por_sector and por_tipo != por_sector:
            inc.aviso("ambito", f"El tipo de centro '{registro.get('tipo_centro')}' contradice el sector "
                                f"'{registro.get('sector')}': prevalece el tipo de centro ({por_tipo})")
            return por_tipo
        if por_sector:
            return por_sector
        inc.aviso("ambito", f"Sector no contemplado '{registro.get('sector')}': se asigna {AMBITO_POR_DEFECTO}")
        return AMBITO_POR_DEFECTO

    def _coordenadas(self, registro: dict[str, Any], inc: comun.Incidencias) -> tuple[float | None, float | None]:
        for campo in ("x_25830", "y_25830"):
            bruto = comun.texto(registro.get(campo))
            if bruto and "," in bruto and comun.numero(bruto) is not None:
                inc.reparado("coordenadas", f"{campo} con coma decimal '{bruto}': se convierte a número "
                                            f"({comun.numero(bruto):.10g})")
        x, y = comun.numero(registro.get("x_25830")), comun.numero(registro.get("y_25830"))
        if x is None or y is None:
            m = re.search(r"POINT\s*\(\s*([\d.]+)\s+([\d.]+)\s*\)", registro.get("WKT") or "", re.I)
            if m:
                x, y = float(m.group(1)), float(m.group(2))
                inc.reparado("coordenadas", "x_25830/y_25830 vacíos: coordenadas tomadas del WKT")
        if x is None or y is None:
            inc.aviso("coordenadas", "Sin coordenadas en el origen")
            return None, None
        try:
            punto = self.conversor.utm_a_wgs84(x, y, 30) if self.conversor else None  # EPSG:25830 -> WGS84
        except Exception as exc:  # noqa: BLE001 - conversor caído
            inc.aviso("coordenadas", f"No se pudieron convertir las coordenadas ({x}, {y}): {exc}")
            return None, None
        if punto is None:
            inc.aviso("coordenadas", f"Coordenadas UTM no convertibles ({x}, {y}): se descartan")
            return None, None
        latitud, longitud = punto
        if not comun.en_rango(latitud, longitud, CAJA_CV):
            inc.aviso("coordenadas", f"Coordenadas fuera de la Comunitat Valenciana ({latitud:.5f}, "
                                     f"{longitud:.5f}): se descartan")
            return None, None
        return latitud, longitud
