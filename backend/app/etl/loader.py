from typing import Any, Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Entidad, Localidad, Provincia


def _upsert_catalogo(session: Session, modelo: type, codigo: str, **valores: Any) -> None:
    fila = session.get(modelo, codigo)
    if fila is None:
        session.add(modelo(codigo=codigo, **valores))
    else:
        for clave, valor in valores.items():
            setattr(fila, clave, valor)


def upsert_entidad(session: Session, data: dict[str, Any]) -> Literal["insertado", "actualizado"]:
    data = dict(data)
    # Provincia y nombre de localidad no son columnas de Entidad: alimentan los catálogos.
    provincia_codigo = data.pop("provincia_codigo", None)
    provincia_nombre = data.pop("provincia_nombre", None)
    localidad_nombre = data.pop("localidad_nombre", None)

    if provincia_codigo and provincia_nombre:
        _upsert_catalogo(session, Provincia, provincia_codigo, nombre=provincia_nombre)
    if data.get("localidad_codigo") and localidad_nombre and provincia_codigo and provincia_nombre:
        _upsert_catalogo(
            session, Localidad, data["localidad_codigo"],
            nombre=localidad_nombre, provincia_codigo=provincia_codigo,
        )
    else:
        # Localidad exige provincia (en_provincia 1..* -> 1): sin ella no se enlaza.
        data["localidad_codigo"] = None

    stmt = select(Entidad).where(
        Entidad.fuente == data["fuente"],
        Entidad.source_id == data["source_id"],
    )
    entidad = session.scalar(stmt)
    if entidad is None:
        entidad = Entidad(**data)
        session.add(entidad)
        session.flush()
        if not data.get("cod_entidad"):
            # Fuentes sin código propio (p. ej. Catalunya): se usa el id interno
            # para que el atributo cod_entidad del esquema global no quede nulo.
            entidad.cod_entidad = str(entidad.id)
            session.flush()
        return "insertado"

    for key, value in data.items():
        if key == "cod_entidad" and value is None:
            continue
        setattr(entidad, key, value)
    session.flush()
    return "actualizado"
