"""Extractor de Canarias (Registro de Entidades Colaboradoras). Mapping: docs/mappings/mapping_CAN.docx"""

import re
from collections import defaultdict
from typing import Any

from ...dominio import normalizacion as comun
from ...dominio.informe import PipelineReport
from .base import Extractor

VOLUNTARIADO = "VOLUNTARIADO_Y_PARTICIPACION_COMUNITARIA"

# E.ambito por area_id. El área 08 ("Varios") se decide por subarea_id.
AMBITO_POR_AREA = {
    "01": "INFANCIA_Y_JUVENTUD",              # Menores Y Juventud
    "02": "MAYORES",                          # Tercera Edad
    "03": "DISCAPACIDAD",                     # Discapacidad
    "04": "SALUD_Y_ATENCION_SOCIOSANITARIA",  # Drogodependencia
    "05": "MUJER",                            # Mujer
    "06": "INCLUSION_SOCIAL",                 # Exclusión Social
    "07": "DISCAPACIDAD",                     # Centros Ocupacionales
    "09": VOLUNTARIADO,                       # Voluntariado (la subárea va a la descripción)
}
AMBITO_POR_SUBAREA_08 = {
    "A": VOLUNTARIADO,                        # Asociaciones de vecinos y juveniles
    "B": "INCLUSION_SOCIAL",                  # Comedores sociales… inserción social
    "C": "INCLUSION_SOCIAL",                  # Igualdad LGTBI
    "D": "MIGRACION",                         # Migración
    "E": "CULTURA_Y_DESARROLLO_COMUNITARIO",  # Culturales, deportivas, socio-educativas
    "F": "CULTURA_Y_DESARROLLO_COMUNITARIO",  # Ciencia, medio ambiente, patrimonio
    "G": "EMPLEO_E_INSERCION_LABORAL",        # Trabajadores, empresarios, sindicatos
    "H": "SALUD_Y_ATENCION_SOCIOSANITARIA",   # Enfermos, área socio-sanitaria
    "I": VOLUNTARIADO,                        # Otros
}
# Respaldo si falta area_id: nombre del área -> código.
AREA_POR_NOMBRE = {
    "menoresyjuventud": "01", "terceraedad": "02", "discapacidad": "03", "drogodependencia": "04",
    "mujer": "05", "exclusionsocial": "06", "centrosocupacionales": "07", "varios": "08", "voluntariado": "09",
}

# Tipos de vía abreviados (máx. 5 caracteres en el origen) -> forma completa.
TIPOS_VIA = {
    "avda": "Avenida", "ctra": "Carretera", "carre": "Carretera", "cmno": "Camino", "urb": "Urbanización",
    "rbla": "Rambla", "psaje": "Pasaje", "trva": "Travesía", "pque": "Parque", "custa": "Cuesta",
    "muell": "Muelle", "sbida": "Subida", "barda": "Barriada", "disem": "Diseminado", "branc": "Barranco",
}
PROVINCIAS_CANARIAS = ("35", "38")


class CanariasExtractor(Extractor):
    fuente = "canarias"

    def clave(self, registro):
        return comun.texto(registro.get("numero_registro"))

    def preparar(self, registros, informe):
        """La misma entidad aparece una vez por subárea: se FUSIONAN las filas con el mismo numero_registro."""
        grupos: dict[str, list[dict[str, Any]]] = defaultdict(list)
        sin_clave = []
        for r in registros:
            k = self.clave(r)
            (grupos[k] if k else sin_clave).append(r)

        resultado = []
        for k, filas in grupos.items():
            if len(filas) == 1:
                resultado.append(filas[0])
                continue
            if all(f == filas[0] for f in filas):
                # Filas idénticas: es un duplicado, no una entidad con varias subáreas.
                informe.add(
                    mensaje=f"Duplicado: {len(filas)} registros idénticos con el mismo numero_registro: "
                            "se conserva el primero y se descartan los demás",
                    severidad="aviso", source_id=k, campo="duplicado",
                )
                resultado.append(filas[0])
                continue
            nombres = {comun.texto(f.get("denominacion")) for f in filas}
            informe.add(
                mensaje=f"{len(filas)} filas con el mismo numero_registro (una por subárea): se fusionan en una entidad"
                + ("" if len(nombres) == 1 else f"; ATENCIÓN, con nombres distintos: {sorted(n or '' for n in nombres)}"),
                severidad="aviso", source_id=k, campo="duplicado",
            )
            fusionado = dict(filas[0])
            fusionado["_filas"] = filas
            resultado.append(fusionado)
        return resultado + sin_clave

    def extraer(self, registro: dict[str, Any], informe: PipelineReport) -> dict[str, Any] | None:
        filas = registro.get("_filas") or [registro]
        source_id = self.clave(registro)
        inc = comun.Incidencias(informe, source_id)
        if not source_id:
            inc.error("source_id", "Registro sin numero_registro: no se puede identificar")
            return None

        # E.nombre (obligatorio)
        nombre = comun.texto(registro.get("denominacion"))
        if not nombre:
            inc.error("nombre", "Registro sin denominación: se descarta")
            return None

        # E.ambito y E.descripción (con varias filas fusionadas se elige el ámbito más específico)
        ambitos = [self._ambito(f, inc if i == 0 else None) for i, f in enumerate(filas)]
        ambito = next((a for a in ambitos if a != VOLUNTARIADO), ambitos[0])
        descripcion = self._descripcion(filas)

        # L.nombre y P.nombre (los códigos los genera el almacén).
        # OJO: direccion_municipio_id es una numeración PROPIA de la fuente, no el código INE
        # (35001 es Las Palmas de Gran Canaria; en el INE, 35001 es Agaete). Solo se usa su prefijo de provincia.
        provincia_codigo, localidad_nombre = self._ubicacion(registro, inc)

        # E.contacto
        tels = comun.telefonos([registro.get("telefono_1"), registro.get("telefono_2")], inc)

        # E.longitud, E.latitud, E.código_postal: el origen no los tiene -> geocodificación
        direccion = self._direccion(registro, inc)
        latitud, longitud, cp = self.coordenadas_del_conversor(inc, registro, localidad_nombre)
        if cp:
            inc.aviso("codigo_postal", f"CP '{cp}' obtenido por geocodificación (el origen no tiene CP)")
        else:
            inc.aviso("codigo_postal", "Sin CP: el origen no lo tiene y la geocodificación no lo ha dado")

        return comun.nueva_entidad(
            self.fuente, source_id, filas if len(filas) > 1 else registro,
            nombre=nombre, ambito=ambito, direccion=direccion,
            codigo_postal=cp, latitud=latitud, longitud=longitud,
            descripcion=descripcion, contacto=comun.unir_contacto(tels),
            url=comun.url(registro.get("pagina_web"), inc),
            localidad_nombre=localidad_nombre,
            provincia_nombre=comun.PROVINCIAS.get(provincia_codigo or ""),
        )

    def _ubicacion(self, registro: dict[str, Any], inc: comun.Incidencias) -> tuple[str | None, str | None]:
        """(provincia_codigo, localidad_nombre).

        OJO: direccion_municipio_id es una numeración PROPIA de la fuente, no el código INE
        (35001 es Las Palmas de Gran Canaria; en el INE, 35001 es Agaete). Solo se usa su prefijo de provincia.
        """
        municipio_id = comun.texto(registro.get("direccion_municipio_id"))
        if municipio_id and municipio_id.isdigit() and len(municipio_id) < 5:
            municipio_id = municipio_id.zfill(5)
        if not municipio_id or not re.fullmatch(r"\d{5}", municipio_id):
            inc.aviso("localidad", f"Código de municipio inválido '{registro.get('direccion_municipio_id')}'")
            municipio_id = None
        provincia_codigo = self._provincia(registro.get("direccion_provincia_id"), municipio_id, inc)
        return provincia_codigo, self._municipio(registro.get("direccion_municipio_nombre"), provincia_codigo, inc)

    def datos_geocodificacion(self, registro: dict[str, Any]) -> dict[str, str | None]:
        inc = comun.Incidencias(PipelineReport(self.fuente, ""), None)  # aquí no se informa: lo hace extraer()
        provincia_codigo, localidad = self._ubicacion(registro, inc)
        return {"calle": comun.calle_para_geocodificar(self._direccion(registro, inc)), "municipio": localidad,
                "cp": None, "provincia": comun.PROVINCIAS.get(provincia_codigo or ""),
                "provincia_codigo": provincia_codigo}

    # ------------------------------------------------------------------
    @staticmethod
    def _ambito(fila: dict[str, Any], inc: comun.Incidencias | None) -> str:
        area = comun.texto(fila.get("area_id")) or AREA_POR_NOMBRE.get(comun.clave(fila.get("area_nombre") or ""))
        if area == "08":
            subarea = comun.texto(fila.get("subarea_id"))
            if subarea in AMBITO_POR_SUBAREA_08:
                return AMBITO_POR_SUBAREA_08[subarea]
            if inc:
                inc.aviso("ambito", f"Área 'Varios' sin subárea reconocida ('{fila.get('subarea_id')}'): "
                                    f"se asigna {VOLUNTARIADO}")
            return VOLUNTARIADO
        if area in AMBITO_POR_AREA:
            return AMBITO_POR_AREA[area]
        if inc:
            inc.aviso("ambito", f"Área no contemplada '{fila.get('area_id')} {fila.get('area_nombre')}': "
                                f"se asigna {VOLUNTARIADO}")
        return VOLUNTARIADO

    @staticmethod
    def _descripcion(filas: list[dict[str, Any]]) -> str | None:
        partes: list[str] = []
        for f in filas:
            valor = comun.texto(f.get("subarea_nombre")) or comun.texto(f.get("area_nombre"))
            if valor:
                # Mayúsculas erróneas de la fuente: 'SociO-Culturales' -> 'Socio-Culturales'
                valor = re.sub(r"([a-záéíóúñ])([A-ZÁÉÍÓÚÑ])(?=-)", lambda m: m.group(1) + m.group(2).lower(), valor)
                if valor not in partes:
                    partes.append(valor)
        return "; ".join(partes) or None

    @staticmethod
    def _direccion(r: dict[str, Any], inc: comun.Incidencias) -> str | None:
        tipo = comun.texto(r.get("direccion_tipo_via"))
        via = comun.texto(r.get("direccion_nombre_via"))
        numero = comun.texto(r.get("direccion_numero"))
        complemento = comun.texto(r.get("direccion_complemento"))
        if not via:
            inc.aviso("direccion", "Sin nombre de vía")
            return None
        original = " ".join(p for p in (tipo, via, numero, complemento) if p)

        tipo_completo = TIPOS_VIA.get((tipo or "").lower(), tipo)
        reparaciones = []
        # 'C/ Doctor Verneau' -> tipo Calle
        if re.match(r"C/\s*", via, re.I):
            via = re.sub(r"^C/\s*", "", via, flags=re.I)
            tipo_completo = tipo_completo or "Calle"
            reparaciones.append("abreviatura 'C/' en el nombre de la vía")
        # Tipo de vía repetido dentro del nombre ('Avda' + 'Avenida De Escaleritas')
        primera = comun.clave(via.split(" ")[0])
        if tipo_completo and primera in {comun.clave(tipo or ""), comun.clave(tipo_completo)}:
            tipo_completo = None
            reparaciones.append("tipo de vía repetido")
        # Número repetido al final del nombre ('Avenida De Escaleritas 64' + '64')
        if numero and via.lower().endswith(" " + numero.lower()):
            via = via[: -len(numero)].rstrip()
            reparaciones.append("número repetido")
        if numero and re.fullmatch(r"s/n\.?", numero, re.I):
            numero = "s/n"

        direccion = " ".join(p for p in (tipo_completo, via) if p)
        direccion += "".join(f", {p}" for p in (numero, complemento) if p)
        if reparaciones:
            inc.reparado("direccion", f"Dirección '{original}' -> '{direccion}' ({', '.join(reparaciones)})")
        if not tipo:
            inc.aviso("direccion", "Sin tipo de vía en el origen")
        return direccion

    @staticmethod
    def _municipio(valor: Any, provincia_codigo: str | None, inc: comun.Incidencias) -> str | None:
        """Nombre oficial del INE buscado POR NOMBRE (el código de la fuente no es el INE)."""
        nombre = comun.texto(valor)
        if not nombre:
            inc.aviso("localidad", "Municipio desconocido ('_U'): el código de la fuente no es el del INE, "
                                   "así que no se puede deducir el nombre")
            return None
        encontrado = comun.municipio_por_nombre(nombre, (provincia_codigo,) if provincia_codigo else ())
        if encontrado:
            return encontrado[1]  # 'Palmas de Gran Canaria (Las)' -> 'Las Palmas de Gran Canaria'
        return comun.reordenar_articulo(nombre)  # 'Laguna (La)' -> 'La Laguna'


    @staticmethod
    def _provincia(valor: Any, municipio_id: str | None, inc: comun.Incidencias) -> str | None:
        codigo = comun.texto(valor)
        if codigo and codigo.isdigit():
            codigo = codigo.zfill(2)
        if codigo not in comun.PROVINCIAS:
            if municipio_id and municipio_id[:2] in comun.PROVINCIAS:
                inc.reparado("provincia", f"Provincia desconocida ('{valor}'): se deduce del municipio "
                                          f"{municipio_id} -> {municipio_id[:2]}")
                codigo = municipio_id[:2]
            else:
                inc.aviso("provincia", f"Provincia desconocida ('{valor}')")
                return None
        elif municipio_id and municipio_id[:2] != codigo:
            inc.reparado("provincia", f"El código de municipio {municipio_id} (provincia {municipio_id[:2]}) es "
                                      f"incoherente con la provincia {codigo}: se ignora el código y la "
                                      f"localidad se toma por su nombre en la provincia {codigo}")
        if codigo not in PROVINCIAS_CANARIAS:
            inc.aviso("provincia", f"Entidad con sede fuera de Canarias ({comun.PROVINCIAS[codigo]}): se mantiene")
        return codigo
