import json
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy.orm import Session

from ..geo.geocoder import get_geocodificador
from ..models import CargaEjecucion
from .extractors import get_extractor
from .loader import upsert_entidad
from .report import PipelineReport, ResultadoRegistro

FUENTES_SOPORTADAS = ("canarias", "catalunya", "valenciana")


def run_pipeline(session: Session, fuente: str, path: Path) -> PipelineReport:
    if fuente not in FUENTES_SOPORTADAS:
        raise ValueError(f"Fuente no soportada: {fuente}")

    report = PipelineReport(fuente=fuente, fichero=str(path))
    ejecucion = CargaEjecucion(fuente=fuente, fichero=str(path), estado="en_curso")
    session.add(ejecucion)
    session.commit()
    report.ejecucion_id = ejecucion.id

    try:
        extractor = get_extractor(fuente)

        # 1. El extractor carga el fichero de origen (CSV, XML o JSON) como lista de diccionarios
        registros = extractor.cargar(path)
        report.total = len(registros)

        # 2. Duplicados (solo CAN hace algo; en CV y CAT devuelve la lista igual)
        registros = extractor.preparar(registros, report)
        report.duplicados = report.total - len(registros)

        # 3. Extractor: registro -> esquema global (semántico)
        for registro in registros:
            antes = len(report.incidencias)
            entidad = extractor.extraer(registro, report)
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
                with session.begin_nested():
                    upsert_entidad(session, entidad)
            except Exception as exc:
                report.erroneos += 1
                report.add(mensaje=f"No se pudo guardar la entidad: {exc}",
                           severidad="error", source_id=entidad["source_id"])
                resultado.incidencias = [*nuevas, report.incidencias[-1]]
                continue

            resultado.estado = "insertado"
            report.correctos += 1
            if any(i.severidad == "reparado" for i in nuevas):
                report.reparados += 1

        ejecucion.estado = "fallida" if report.total and not report.correctos else "completada"
    except Exception as exc:
        session.rollback()
        report.add(mensaje=f"Error procesando el fichero: {exc}", severidad="error")
        ejecucion = session.get(CargaEjecucion, report.ejecucion_id)
        if ejecucion is not None:
            ejecucion.estado = "fallida"
    finally:
        get_geocodificador().cerrar()  # Guarda la caché aunque la carga falle y cierra el navegador.
        ejecucion = session.get(CargaEjecucion, report.ejecucion_id) if ejecucion else None
        if ejecucion is not None:
            ejecucion.total = report.total
            ejecucion.correctos = report.correctos
            ejecucion.reparados = report.reparados
            ejecucion.erroneos = report.erroneos
            ejecucion.duplicados = report.duplicados
            ejecucion.incidencias = json.dumps(
                [asdict(item) for item in report.incidencias], ensure_ascii=False
            )
            ejecucion.finalizada_en = datetime.now(timezone.utc)
            session.commit()

    return report
