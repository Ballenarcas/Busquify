import json
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy.orm import Session

from ..models import CargaEjecucion
from .extractors import get_extractor
from .loader import upsert_entidad
from .report import PipelineReport
from .mappings import campo_propio
from .transform import AMBITO_POR_DEFECTO, build_entidad, clave_duplicado, geocodificar_entidad

FUENTES_SOPORTADAS = ("canarias", "catalunya", "valenciana")


def run_pipeline(
    session: Session, fuente: str, path: Path | None, geocodificar: int = 0
) -> PipelineReport:
    """Extrae del wrapper, transforma y carga.

    ``geocodificar``: máximo de entidades sin coordenadas que se geocodifican
    (0 = ninguna, negativo = todas).
    """

    if fuente not in FUENTES_SOPORTADAS:
        raise ValueError(f"Fuente no soportada: {fuente}")

    fichero = str(path) if path is not None else f"wrapper:{fuente}"
    report = PipelineReport(fuente=fuente, fichero=fichero)
    ejecucion = CargaEjecucion(fuente=fuente, fichero=fichero, estado="en_curso")
    session.add(ejecucion)
    session.commit()
    report.ejecucion_id = ejecucion.id

    try:
        extractor = get_extractor(fuente)
        vistos: set[str] = set()
        por_nombre_direccion: dict[str, str] = {}
        sin_cp = ambito_por_defecto = 0
        for index, row in enumerate(extractor.extract(path), start=1):
            report.total += 1
            entidad, incidencias = build_entidad(fuente, row, index)

            # Duplicado exacto de clave: se conserva la primera aparición (el esquema
            # global solo admite un ámbito, así que no se fusiona) y se descarta el resto.
            if entidad is not None and entidad["source_id"] in vistos:
                report.erroneos += 1
                report.duplicados += 1
                report.add(
                    mensaje="Registro duplicado en la carga: se conserva la primera aparición",
                    severidad="error",
                    source_id=entidad["source_id"],
                    campo="source_id",
                )
                continue

            if entidad is not None and entidad["latitud"] is None and geocodificar:
                geocodificar -= 1
                incidencias.extend(geocodificar_entidad(entidad))

            report.incidencias.extend(incidencias)
            has_error = any(item.severidad == "error" for item in incidencias)
            has_repair = any(item.severidad == "reparado" for item in incidencias)
            if entidad is None or has_error:
                report.erroneos += 1
                continue

            vistos.add(entidad["source_id"])
            clave = clave_duplicado(entidad["nombre"], entidad["direccion"])
            previo = por_nombre_direccion.setdefault(clave, entidad["source_id"])
            if previo != entidad["source_id"]:
                report.add(
                    mensaje=f"Probable duplicado de {previo}: mismo nombre y dirección",
                    severidad="aviso",
                    source_id=entidad["source_id"],
                    campo="duplicado",
                )

            try:
                with session.begin_nested():
                    upsert_entidad(session, entidad)
            except Exception as exc:
                report.erroneos += 1
                report.add(
                    mensaje=f"No se pudo guardar la entidad: {exc}",
                    severidad="error",
                    source_id=entidad["source_id"],
                )
                continue

            report.correctos += 1
            if has_repair:
                report.reparados += 1
            sin_cp += entidad["codigo_postal"] is None
            ambito_por_defecto += entidad["ambito"] == AMBITO_POR_DEFECTO

        # Datos que la fuente no publica en absoluto: un aviso por carga, no por registro.
        if sin_cp and not campo_propio(fuente, "codigo_postal"):
            report.add(
                mensaje=f"La fuente no proporciona código postal ({sin_cp} entidades sin CP)",
                severidad="aviso", campo="codigo_postal",
            )
        if ambito_por_defecto and not campo_propio(fuente, "ambito"):
            report.add(
                mensaje=f"La fuente no publica ámbito: se asigna {AMBITO_POR_DEFECTO} "
                f"a {ambito_por_defecto} entidades",
                severidad="aviso", campo="ambito",
            )
        ejecucion.estado = "fallida" if report.total and not report.correctos else "completada"
    except Exception as exc:
        session.rollback()
        report.add(mensaje=f"Error procesando el fichero: {exc}", severidad="error")
        ejecucion = session.get(CargaEjecucion, report.ejecucion_id)
        if ejecucion is not None:
            ejecucion.estado = "fallida"
    finally:
        ejecucion = session.get(CargaEjecucion, report.ejecucion_id) if ejecucion else None
        if ejecucion is not None:
            ejecucion.total = report.total
            ejecucion.correctos = report.correctos
            ejecucion.reparados = report.reparados
            ejecucion.erroneos = report.erroneos
            ejecucion.incidencias = json.dumps(
                [asdict(item) for item in report.incidencias], ensure_ascii=False
            )
            ejecucion.finalizada_en = datetime.now(timezone.utc)
            session.commit()

    return report
