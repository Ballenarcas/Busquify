import shutil
import tempfile
from pathlib import Path
from typing import Any

from fastapi import APIRouter, File, HTTPException, UploadFile

from ..wrappers import get_wrapper

router = APIRouter(prefix="/wrappers", tags=["Wrappers"])


@router.post("/{fuente}", summary="Convierte el fichero de la fuente a JSON")
def convertir(fuente: str, file: UploadFile = File(...)) -> list[dict[str, Any]]:
    wrapper = get_wrapper(fuente)
    if wrapper is None:
        raise HTTPException(status_code=404, detail=f"Wrapper desconocido: {fuente}")

    sufijo = Path(file.filename or "").suffix
    with tempfile.NamedTemporaryFile(delete=False, suffix=sufijo) as tmp:
        shutil.copyfileobj(file.file, tmp)
        ruta = Path(tmp.name)
    try:
        return wrapper.a_json(ruta)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"No se pudo convertir el fichero: {exc}") from exc
    finally:
        ruta.unlink(missing_ok=True)
