from typing import Any, Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Entidad, Localidad, Provincia


def upsert_entidad(session: Session, data: dict[str, Any]) -> Literal["insertado", "actualizado"]:
    data = dict(data)
    if data.get("localidad_codigo") and data.get("localidad_nombre"):
        locality = session.get(Localidad, data["localidad_codigo"])
        if locality is None:
            session.add(Localidad(codigo=data["localidad_codigo"], nombre=data["localidad_nombre"]))
        else:
            locality.nombre = data["localidad_nombre"]
    else:
        data["localidad_codigo"] = None
    if data.get("provincia_codigo") and data.get("provincia_nombre"):
        province = session.get(Provincia, data["provincia_codigo"])
        if province is None:
            session.add(Provincia(codigo=data["provincia_codigo"], nombre=data["provincia_nombre"]))
        else:
            province.nombre = data["provincia_nombre"]
    else:
        data["provincia_codigo"] = None
    stmt = select(Entidad).where(
        Entidad.fuente == data["fuente"],
        Entidad.source_id == data["source_id"],
    )
    entidad = session.scalar(stmt)
    if entidad is None:
        session.add(Entidad(**data))
        session.flush()
        if not data.get("cod_entidad"):
            # Fuentes sin código propio (p. ej. Catalunya): se usa el id interno
            # para que el atributo cod_entidad del esquema global no quede nulo.
            entidad = session.scalar(stmt)
            entidad.cod_entidad = str(entidad.id)
            session.flush()
        return "insertado"

    for key, value in data.items():
        if key == "cod_entidad" and value is None:
            continue
        setattr(entidad, key, value)
    session.flush()
    return "actualizado"
