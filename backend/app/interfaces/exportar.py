"""Ficheros de evaluación de la entrega 1 (instrucciones PostDemo).

Para cada extractor, tras cargar su fichero en una base de datos VACÍA:
  Informe_XXX.txt  número de correctos insertados, reparados (error y acción) y rechazados (error)
  Datos_XXX.txt    las tablas resultantes (provincias, localidades, entidades) en forma tabular
"""

import tempfile
import textwrap
from collections import defaultdict
from pathlib import Path

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from .. import composicion
from ..dominio.informe import Incidencia, PipelineReport
from ..infraestructura.persistencia.db import Base
from ..infraestructura.persistencia.modelos import Entidad, Localidad, Provincia

SIGLAS = {"canarias": "CAN", "catalunya": "CAT", "valenciana": "CV"}
NOMBRES = {"canarias": "Canarias", "catalunya": "Catalunya", "valenciana": "Comunitat Valenciana"}


def _por_registro(incidencias: list[Incidencia]) -> dict[str, list[Incidencia]]:
    grupos: dict[str, list[Incidencia]] = defaultdict(list)
    for i in incidencias:
        grupos[i.source_id or "(sin identificador)"].append(i)
    return grupos


def informe_txt(fuente: str, fichero: Path, r: PipelineReport, nombres: dict[str, str]) -> str:
    errores = _por_registro([i for i in r.incidencias if i.severidad == "error"])
    por_registro = _por_registro([i for i in r.incidencias if i.campo != "duplicado"])
    duplicados = [i for i in r.incidencias if i.campo == "duplicado"]

    s = [
        f"Informe de carga {SIGLAS[fuente]} ({NOMBRES[fuente]})",
        f"Fichero: {fichero.name}",
        "Base de datos vacía antes de la carga",
        "",
        f"Registros leídos: {r.total}",
        f"Correctos insertados: {r.correctos} ({r.reparados} de ellos reparados)",
        f"Rechazados: {r.erroneos}",
        f"Duplicados: {r.duplicados}",
        "",
        f"Registros reparados ({r.reparados}):",
    ]
    for sid, incs in por_registro.items():
        campos = {i.campo for i in incs if i.severidad == "reparado"}
        if not campos or sid in errores:
            continue
        s.append(f"{sid} {nombres.get(sid, '')}".rstrip())
        # Del campo reparado se muestra también su aviso, si lo hay: ahí suele estar el error detectado.
        s += [f"  {i.campo}: {i.mensaje}" for i in incs if i.campo in campos]
    s += ["", f"Registros rechazados ({r.erroneos}):"]
    s += [f"{sid}: {i.mensaje}" for sid, incs in errores.items() for i in incs] or ["Ninguno"]
    s += ["", f"Duplicados ({r.duplicados}):"]
    s += [f"{i.source_id}: {i.mensaje}" for i in duplicados] or ["Ninguno"]
    return "\n".join(s) + "\n"


def _tabla(titulo: str, columnas: list[tuple[str, int]], filas: list[list]) -> str:
    """Tabla de texto con bordes. Cada columna tiene un ancho máximo y el texto largo salta de línea
    dentro de su celda, para que la tabla quepa en el Bloc de notas sin partir las filas."""
    cabecera = [c for c, _ in columnas]
    texto = [[("" if v is None else str(v)) for v in fila] for fila in filas]
    anchos = [max(len(c), min(maximo, max([0] + [len(f[i]) for f in texto]))) for i, (c, maximo) in enumerate(columnas)]
    borde = "+" + "+".join("-" * (a + 2) for a in anchos) + "+"

    def fila(valores: list[str]) -> list[str]:
        celdas = [textwrap.wrap(v, a, break_on_hyphens=False) or [""] for v, a in zip(valores, anchos)]
        alto = max(len(c) for c in celdas)
        return ["| " + " | ".join((c[k] if k < len(c) else "").ljust(a) for c, a in zip(celdas, anchos)) + " |"
                for k in range(alto)]

    lineas = [f"{titulo} ({len(filas)} filas)", borde, *fila(cabecera), borde]
    for f in texto:
        lineas += [*fila(f), borde]
    return "\n".join(lineas) + "\n"


def _coord(valor: float | None) -> str | None:
    return None if valor is None else f"{valor:.6f}"


def datos_txt(fuente: str, fichero: Path, session: Session) -> str:
    entidades = session.scalars(select(Entidad).order_by(Entidad.cod_entidad)).all()
    localidades = session.scalars(select(Localidad).order_by(Localidad.codigo)).all()
    provincias = session.scalars(select(Provincia).order_by(Provincia.codigo)).all()
    return "\n".join([
        f"Datos del almacén tras la carga {SIGLAS[fuente]} ({NOMBRES[fuente]}) de {fichero.name}",
        "",
        _tabla("Provincia", [("codigo", 6), ("nombre", 40)], [[p.codigo, p.nombre] for p in provincias]),
        _tabla("Localidad", [("codigo", 6), ("nombre", 45), ("provincia_codigo", 16)],
               [[l.codigo, l.nombre, l.provincia_codigo] for l in localidades]),
        # Entidad en dos tablas unidas por cod_entidad: con todas las columnas no cabría a lo ancho.
        _tabla("Entidad: datos",
               [("cod_entidad", 11), ("nombre", 28), ("ambito", 40), ("descripcion", 24),
                ("localidad_codigo", 16), ("source_id", 14)],
               [[e.cod_entidad, e.nombre, e.ambito, e.descripcion, e.localidad_codigo, e.source_id]
                for e in entidades]),
        _tabla("Entidad: ubicación y contacto",
               [("cod_entidad", 11), ("direccion", 26), ("codigo_postal", 13), ("latitud", 10), ("longitud", 11),
                ("contacto", 24), ("URL", 24)],
               [[e.cod_entidad, e.direccion, e.codigo_postal, _coord(e.latitud), _coord(e.longitud),
                 e.contacto, e.url] for e in entidades]),
    ])


def exportar(fuente: str, fichero: Path, carpeta: Path) -> PipelineReport:
    """Carga `fichero` en una base SQLite nueva y vacía y escribe Informe_XXX.txt y Datos_XXX.txt."""
    carpeta.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        engine = create_engine(f"sqlite:///{Path(tmp, 'vacia.db').as_posix()}")
        Base.metadata.create_all(engine)
        try:
            with Session(engine) as session:
                informe = composicion.cargar(session, fuente, fichero)
                nombres = {e.source_id: e.nombre for e in session.scalars(select(Entidad))}
                sigla = SIGLAS[fuente]
                (carpeta / f"Informe_{sigla}.txt").write_text(
                    informe_txt(fuente, fichero, informe, nombres), encoding="utf-8-sig")
                (carpeta / f"Datos_{sigla}.txt").write_text(datos_txt(fuente, fichero, session), encoding="utf-8-sig")
        finally:
            engine.dispose()  # Windows: liberar el fichero antes de borrar la carpeta temporal
    return informe
