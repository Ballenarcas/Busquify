"""API de carga: el formulario de carga la usa para llenar y vaciar el almacén."""

import tempfile
from pathlib import Path
from typing import Literal

import httpx
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ... import composicion
from ...aplicacion.cargar import FUENTES_SOPORTADAS, borrar_almacen, historial_de_cargas
from ...dominio.informe import PipelineReport
from ...infraestructura.http import ConversorHTTP
from ...infraestructura.persistencia.almacen import AlmacenSQL
from ...infraestructura.persistencia.db import get_session
from .esquemas import CargaOut, CargaResumen, IncidenciaOut

router = APIRouter(prefix="/load", tags=["Carga"])


class SeleccionFuentes(BaseModel):
    fuentes: list[Literal["canarias", "catalunya", "valenciana"]] = Field(
        ..., min_length=1, description="Fuentes a cargar: cada wrapper sirve su propio dataset"
    )
    ver_navegador: bool = Field(False, description="Mostrar la ventana del navegador del scraper")


def _ver_navegador(visible: bool) -> None:
    """Muestra u oculta el navegador del scraper. Si se pidió verlo y el conversor no lo acepta, se
    avisa en vez de cargar sin enseñarlo; si no se pidió, la carga sigue igual."""
    try:
        ConversorHTTP.ver_navegador(visible)
    except httpx.HTTPError as e:
        if visible:
            raise HTTPException(502, f"El conversor no ha podido mostrar el navegador ({e}). "
                                     "¿Está arrancado con la versión actual? Reinicia los servicios.") from e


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
    """Para cada fuente: su wrapper (REST) sirve su dataset en JSON, el extractor lo transforma al
    esquema global (con el conversor de coordenadas) y se guarda en el almacén. Un informe por fuente.

    Si falta el fichero de una fuente o su wrapper no responde, su carga queda `fallida` con el motivo.
    """
    _ver_navegador(seleccion.ver_navegador)
    return [_informe(composicion.cargar(session, f)) for f in dict.fromkeys(seleccion.fuentes)]


@router.delete("", summary="Borra el almacén de datos")
def delete_warehouse(session: Session = Depends(get_session)) -> dict[str, int]:
    """Vacía el almacén: entidades, localidades, provincias e historial de cargas."""
    return borrar_almacen(AlmacenSQL(session))


@router.post("/{fuente}", response_model=CargaOut, summary="Carga un fichero subido de una fuente")
def load_source(
    fuente: str,
    file: UploadFile = File(...),
    ver_navegador: bool = Form(False),
    session: Session = Depends(get_session),
) -> CargaOut:
    fuente = fuente.lower()
    if fuente not in FUENTES_SOPORTADAS:
        raise HTTPException(
            status_code=400,
            detail=f"Fuente no soportada. Valores posibles: {', '.join(FUENTES_SOPORTADAS)}",
        )
    _ver_navegador(ver_navegador)

    # Se guarda en una carpeta temporal de la API de carga y se ENVÍA al wrapper de la fuente, que
    # lo devuelve en JSON: el wrapper no necesita acceso a este disco (puede estar en otro servidor).
    filename = Path(file.filename or f"{fuente}.dat").name
    with tempfile.TemporaryDirectory() as carpeta:
        target = Path(carpeta) / filename
        target.write_bytes(file.file.read())
        informe = _informe(composicion.cargar(session, fuente, target))
    informe.fichero = filename
    return informe


@router.get("/runs", response_model=list[CargaResumen], summary="Historial de cargas")
def list_runs(
    limit: int = Query(20, ge=1, le=200),
    session: Session = Depends(get_session),
) -> list:
    return historial_de_cargas(AlmacenSQL(session), limit)
