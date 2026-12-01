"""API de carga: el formulario de carga la usa para llenar y vaciar el almacén."""

from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ... import composicion
from ...aplicacion.cargar import FUENTES_SOPORTADAS, borrar_almacen, historial_de_cargas
from ...config import get_settings
from ...dominio.informe import PipelineReport
from ...infraestructura.persistencia.almacen import AlmacenSQL
from ...infraestructura.persistencia.db import get_session
from .esquemas import CargaOut, CargaResumen, IncidenciaOut

router = APIRouter(prefix="/load", tags=["Carga"])


class SeleccionFuentes(BaseModel):
    fuentes: list[Literal["canarias", "catalunya", "valenciana"]] = Field(
        ..., min_length=1, description="Fuentes a cargar: cada wrapper sirve su dataset de data/raw/"
    )


def _informe(report: PipelineReport) -> CargaOut:
    return CargaOut(
        ejecucion_id=report.ejecucion_id,
        fuente=report.fuente,
        fichero=report.fichero,
        total=report.total,
        correctos=report.correctos,
        reparados=report.reparados,
        erroneos=report.erroneos,
        duplicados=report.duplicados,
        incidencias=[IncidenciaOut.model_validate(item) for item in report.incidencias],
    )


@router.post("", response_model=list[CargaOut], summary="Carga las fuentes seleccionadas")
def load_sources(seleccion: SeleccionFuentes, session: Session = Depends(get_session)) -> list[CargaOut]:
    """Para cada fuente: su wrapper (REST) sirve el dataset de `data/raw/` en JSON, el extractor lo
    transforma al esquema global y se guarda en el almacén. Devuelve un informe por fuente.

    Si falta el fichero de una fuente o su wrapper no responde, su carga queda `fallida` con el motivo.
    """
    return [_informe(composicion.cargar(session, f)) for f in dict.fromkeys(seleccion.fuentes)]


@router.delete("", summary="Borra el almacén de datos")
def delete_warehouse(session: Session = Depends(get_session)) -> dict[str, int]:
    """Vacía el almacén: entidades, localidades, provincias e historial de cargas."""
    return borrar_almacen(AlmacenSQL(session))


@router.post("/{fuente}", response_model=CargaOut, summary="Carga un fichero subido de una fuente")
def load_source(
    fuente: str,
    file: UploadFile = File(...),
    session: Session = Depends(get_session),
) -> CargaOut:
    fuente = fuente.lower()
    if fuente not in FUENTES_SOPORTADAS:
        raise HTTPException(
            status_code=400,
            detail=f"Fuente no soportada. Valores posibles: {', '.join(FUENTES_SOPORTADAS)}",
        )

    settings = get_settings()
    settings.ensure_directories()
    target_dir = settings.raw_data_dir / fuente
    target_dir.mkdir(parents=True, exist_ok=True)
    filename = Path(file.filename or f"{fuente}.dat").name
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    target = target_dir / f"{timestamp}_{filename}"
    target.write_bytes(file.file.read())

    # El wrapper de la fuente sirve el fichero subido (está en data/raw/, carpeta permitida).
    return _informe(composicion.cargar(session, fuente, target))


@router.get("/runs", response_model=list[CargaResumen], summary="Historial de cargas")
def list_runs(
    limit: int = Query(20, ge=1, le=200),
    session: Session = Depends(get_session),
) -> list:
    return historial_de_cargas(AlmacenSQL(session), limit)
