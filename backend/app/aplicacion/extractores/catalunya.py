"""Extractor de Catalunya (Registre d'ONGD). Mapping: docs/mappings/mapping_CAT.docx"""

from typing import Any

from ...dominio import normalizacion as comun
from ...dominio.informe import PipelineReport
from .base import Extractor

# E.ámbito: la fuente no lo trae. Lo elige una IA entre los 12 de comun.AMBITOS
# (ver app/etl/clasificador_ambito.py); si no se puede, se usa AMBITO_POR_DEFECTO_CAT.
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

    def preparar(self, registros: list[dict[str, Any]], informe: PipelineReport) -> list[dict[str, Any]]:
        """Quita duplicados y clasifica con IA, en lotes, el ámbito de todas las entidades del fichero."""
        registros = super().preparar(registros, informe)
        clasificador = self.clasificador
        entidades = [d for d in map(self._datos_ia, registros) if d["nombre"]]
        if not clasificador.disponible:
            sin_clasificar = sum(1 for d in entidades if not clasificador.ambito(d["nombre"], d["naturalesa"]))
            if sin_clasificar:
                informe.add(mensaje=f"Clasificación de ámbito con IA no disponible (falta la clave de la API o "
                                    f"CLASIFICACION_IA_ACTIVA=false): {sin_clasificar} entidades sin ámbito en la "
                                    f"caché reciben '{clasificador.por_defecto}'",
                            severidad="aviso", campo="ambito")
            return registros
        nuevas = clasificador.clasificar(entidades)
        if nuevas:
            informe.add(mensaje=f"{nuevas} entidades clasificadas por ámbito con IA ({clasificador.modelo})",
                        severidad="aviso", campo="ambito")
        return registros

    @staticmethod
    def _datos_ia(registro: dict[str, Any]) -> dict[str, str | None]:
        """Lo que se envía a la IA para elegir el ámbito: nombre, naturaleza jurídica y web."""
        nombre = comun.texto(registro.get("nom_de_l_entitat"))
        if nombre and " " not in nombre:
            nombre = comun.separar_palabras(nombre)
        naturalesa = comun.texto(registro.get("naturalesa"))
        return {"nombre": nombre, "naturalesa": NATURALESA.get(naturalesa or "", naturalesa),
                "web": comun.texto(registro.get("web"))}

    def _ambito(self, registro: dict[str, Any], inc: comun.Incidencias) -> str:
        clasificador = self.clasificador
        datos = self._datos_ia(registro)
        ambito = clasificador.ambito(datos["nombre"], datos["naturalesa"])
        if ambito:
            return ambito
        if clasificador.disponible:
            inc.aviso("ambito", f"La IA no ha podido clasificar el ámbito: se asigna "
                                f"'{clasificador.por_defecto}' por defecto")
        return clasificador.por_defecto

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

        # E.dirección, L.nombre, E.código_postal, P.código
        direccion, localidad_nombre, cp, provincia_codigo = self._ubicacion(registro, inc)

        # E.descripción
        naturalesa = comun.texto(registro.get("naturalesa"))
        descripcion = NATURALESA.get(naturalesa or "") or (comun.separar_palabras(naturalesa) if naturalesa else None)

        # E.contacto
        tels = comun.telefonos([registro.get("tel_fon"), registro.get("tel_fon_m_bil")], inc)
        correo = comun.email(registro.get("correu_electr_nic"), inc)
        contacto = comun.unir_contacto([*tels, correo])

        # E.longitud, E.latitud: el origen no los tiene -> geocodificación
        latitud, longitud, cp_geo = self.coordenadas_del_wrapper(inc, registro, localidad_nombre)
        # El CP del origen se comprueba con el de CartoCiudad para la dirección (hay CP erróneos):
        # el de CartoCiudad siempre manda.
        cp = comun.comprobar_codigo_postal(inc, cp, cp_geo)
        if cp and not provincia_codigo:
            provincia_codigo = cp[:2]

        return comun.nueva_entidad(
            self.fuente, source_id, registro,
            nombre=nombre, ambito=self._ambito(registro, inc), direccion=direccion, codigo_postal=cp,
            latitud=latitud, longitud=longitud,
            descripcion=descripcion, contacto=contacto, url=comun.url(registro.get("web"), inc),
            localidad_nombre=localidad_nombre,
            provincia_nombre=comun.PROVINCIAS.get(provincia_codigo or ""),
        )

    def _ubicacion(self, registro: dict[str, Any], inc: comun.Incidencias
                   ) -> tuple[str | None, str | None, str | None, str | None]:
        """(dirección, localidad, CP, código de provincia) con sus reparaciones y avisos."""
        direccion = self._separar(registro.get("adre_a"), "direccion", inc, numeros=True, preposiciones=True)
        if not direccion:
            inc.aviso("direccion", "Sin dirección")
        localidad_nombre, municipio_ine = self._municipio(registro.get("municipi"), inc)
        cp = self._codigo_postal(registro.get("codi_postal"), municipio_ine, inc)
        # La provincia sale del municipio y, si no se reconoce, del CP (el CP es lo que menos pesa).
        if municipio_ine:
            provincia_codigo = municipio_ine[:2]
        elif comun.cp_valido(cp):
            provincia_codigo = cp[:2]
        else:
            provincia_codigo = None
            inc.aviso("provincia", "No se puede determinar la provincia (sin CP válido ni municipio reconocido)")
        return direccion, localidad_nombre, cp, provincia_codigo

    def datos_geocodificacion(self, registro: dict[str, Any]) -> dict[str, str | None]:
        inc = comun.Incidencias(PipelineReport(self.fuente, ""), None)  # aquí no se informa: lo hace extraer()
        direccion, localidad, cp, provincia_codigo = self._ubicacion(registro, inc)
        return {"calle": comun.calle_para_geocodificar(direccion), "municipio": localidad, "cp": cp,
                "provincia": comun.PROVINCIAS.get(provincia_codigo or ""), "provincia_codigo": provincia_codigo}

    @staticmethod
    def _separar(valor: Any, campo: str, inc: comun.Incidencias, numeros: bool = False,
                 preposiciones: bool = False) -> str | None:
        """Los textos de esta fuente llegan sin espacios: se separan de forma heurística (aviso)."""
        t = comun.texto(valor)
        if not t or " " in t:
            return t
        nuevo = comun.separar_palabras(t, numeros=numeros, preposiciones=preposiciones)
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
            # El municipio está validado con la tabla del INE: el prefijo de provincia del CP es el erróneo.
            nuevo = municipio_ine[:2] + cp[2:]
            inc.reparado("codigo_postal", f"CP '{cp}' de otra provincia que el municipio: se corrige el "
                                          f"prefijo -> '{nuevo}' (provincia del municipio)")
            return nuevo
        return cp
