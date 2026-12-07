"""Casos de uso del almacén: cargar una fuente, borrar el almacén, buscar e historial.

Solo dependen de los puertos (aplicacion/puertos.py) y del dominio: no saben si los registros
llegan por HTTP desde un wrapper, ni qué base de datos hay detrás.
"""

from pathlib import Path
from typing import Any

from ..dominio.informe import PipelineReport, ResultadoRegistro
from .extractores import get_extractor
from .puertos import Almacen, ClasificadorAmbito, ConversorCoordenadas, FuenteDeRegistros

FUENTES_SOPORTADAS = ("canarias", "catalunya", "valenciana")

# Criterios de búsqueda obligatorios (R5): si falta alguno, el registro se rechaza.
CRITERIOS_BUSQUEDA = {
    "codigo_postal": "código postal",
    "localidad_nombre": "localidad",
    "provincia_nombre": "provincia",
    "ambito": "ámbito",
    "latitud": "coordenadas",
}


def criterios_que_faltan(entidad: dict[str, Any]) -> list[str]:
    """Criterios de búsqueda obligatorios vacíos en la entidad (las coordenadas cuentan como uno)."""
    faltan = [campo for campo in CRITERIOS_BUSQUEDA if entidad.get(campo) in (None, "")]
    if "latitud" not in faltan and entidad.get("longitud") in (None, ""):
        faltan.append("latitud")
    return faltan


def cargar_fuente(
    fuente: str,
    fichero: Path | None,
    *,
    origen: FuenteDeRegistros,
    almacen: Almacen,
    conversor: ConversorCoordenadas | None = None,
    clasificador: ClasificadorAmbito | None = None,
    exigir_criterios: bool = True,
) -> PipelineReport:
    """Wrapper -> extractor -> almacén, con su informe. `fichero` None: el dataset por defecto del wrapper."""
    if fuente not in FUENTES_SOPORTADAS:
        raise ValueError(f"Fuente no soportada: {fuente}")

    nombre = str(fichero) if fichero is not None else f"wrapper:{fuente}"
    report = PipelineReport(fuente=fuente, fichero=nombre)
    report.ejecucion_id = almacen.iniciar_carga(fuente, nombre)
    estado = "completada"
    try:
        extractor = get_extractor(fuente, conversor, clasificador)

        # 1. El wrapper de la fuente sirve sus registros en JSON (lista de diccionarios)
        registros = origen.registros(fuente, fichero)
        report.total = len(registros)

        # 2. Duplicados dentro del fichero (Canarias los fusiona; CAT clasifica además el ámbito con IA)
        registros = extractor.preparar(registros, report)
        report.duplicados = report.total - len(registros)

        # 3. Extractor: registro -> esquema global (semántico) -> almacén
        for registro in registros:
            antes = len(report.incidencias)
            entidad = extractor.extraer(registro, report)
            if exigir_criterios and entidad is not None and not any(i.severidad == "error" for i in report.incidencias[antes:]):
                for campo in criterios_que_faltan(entidad):
                    report.add(mensaje=f"Sin {CRITERIOS_BUSQUEDA[campo]}, que es un criterio de búsqueda "
                                       "obligatorio: se rechaza el registro",
                               severidad="error", source_id=entidad["source_id"],
                               campo="coordenadas" if campo == "latitud" else campo.replace("_nombre", ""))
            nuevas = report.incidencias[antes:]      # incidencias de ESTE registro

            resultado = ResultadoRegistro(
                source_id=entidad["source_id"] if entidad else extractor.clave(registro),
                nombre=entidad["nombre"] if entidad else None,
                estado="rechazado", incidencias=nuevas,
            )
            report.registros.append(resultado)

            if entidad is None or any(i.severidad == "error" for i in nuevas):
                report.erroneos += 1
                continue
            try:
                almacen.guardar_entidad(entidad)
            except Exception as exc:  # noqa: BLE001 - un registro que no se puede guardar no tumba la carga
                report.erroneos += 1
                report.add(mensaje=f"No se pudo guardar la entidad: {exc}",
                           severidad="error", source_id=entidad["source_id"])
                resultado.incidencias = [*nuevas, report.incidencias[-1]]
                continue

            resultado.estado = "insertado"
            report.correctos += 1
            if any(i.severidad == "reparado" for i in nuevas):
                report.reparados += 1

        estado = "fallida" if report.total and not report.correctos else "completada"
    except Exception as exc:  # noqa: BLE001 - wrapper caído, fichero ilegible...: se informa
        almacen.deshacer()
        report.add(mensaje=f"Error procesando el fichero: {exc}", severidad="error")
        estado = "fallida"
    finally:
        almacen.terminar_carga(report.ejecucion_id, report, estado)
    return report


def borrar_almacen(almacen: Almacen) -> dict[str, int]:
    return almacen.borrar_todo()


def buscar_entidades(almacen: Almacen, filtros: dict[str, Any], pagina: int, tamano: int) -> tuple[int, list[Any]]:
    return almacen.buscar(filtros, pagina, tamano)


def entidades_en_mapa(almacen: Almacen, filtros: dict[str, Any], limite: int) -> list[Any]:
    return almacen.buscar_con_coordenadas(filtros, limite)


def historial_de_cargas(almacen: Almacen, limite: int) -> list[Any]:
    return almacen.historial(limite)
