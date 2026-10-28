from typing import Any

from fastapi import APIRouter, HTTPException, Query

from ..wrappers import get_wrapper

router = APIRouter(prefix="/wrappers", tags=["Wrappers"])


@router.get("/{fuente}/search", summary="Consulta directa a la fuente mediante su wrapper")
def wrapper_search(
    fuente: str,
    q: str | None = Query(None, description="Texto libre"),
    municipio: str | None = Query(None, description="Municipio"),
) -> dict[str, Any]:
    wrapper = get_wrapper(fuente)
    if wrapper is None:
        raise HTTPException(status_code=404, detail=f"Wrapper desconocido: {fuente}")
    try:
        items = wrapper.search(q=q, municipio=municipio)
    except NotImplementedError as exc:
        raise HTTPException(status_code=501, detail=str(exc)) from exc
    return {"fuente": fuente, "items": items}
