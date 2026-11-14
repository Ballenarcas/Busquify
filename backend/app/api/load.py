from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_session
from ..etl.pipeline import FUENTES_SOPORTADAS, run_pipeline
from ..models import CargaEjecucion
from ..schemas import CargaOut, CargaResumen, IncidenciaOut

router = APIRouter(prefix="/load", tags=["Carga"])


@router.post("/{fuente}", response_model=CargaOut, summary="Carga un fichero de una fuente")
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

    report = run_pipeline(session, fuente, target)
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


@router.get("/runs", response_model=list[CargaResumen], summary="Historial de cargas")
def list_runs(
    limit: int = Query(20, ge=1, le=200),
    session: Session = Depends(get_session),
) -> list[CargaEjecucion]:
    return list(
        session.scalars(
            select(CargaEjecucion).order_by(CargaEjecucion.id.desc()).limit(limit)
        ).all()
    )
