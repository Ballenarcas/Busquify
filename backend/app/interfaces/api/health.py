from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from ...config import get_settings
from ...infraestructura.persistencia.db import get_session

router = APIRouter(tags=["Sistema"])


@router.get("/health", summary="Estado del servicio")
def health(session: Session = Depends(get_session)) -> dict[str, str]:
    try:
        session.execute(text("SELECT 1"))
        database = "ok"
    except Exception:
        database = "error"
    settings = get_settings()
    return {"status": "ok", "version": settings.version, "database": database}
