"""CLI de demostración del ETL.

Ejecuta el pipeline completo (extractor -> transformación -> almacén) sin
necesitar la API::

    python -m app.cli --todas
    python -m app.cli --fichero ruta/al/dataset.csv
    python -m app.cli --resumen
"""

import argparse
import re
import sys
from pathlib import Path

from sqlalchemy import func, select

from .config import get_settings
from .db import Base, SessionLocal, engine
from .etl.detect import detect_fuente
from .etl.pipeline import FUENTES_SOPORTADAS, run_pipeline
from .etl.report import PipelineReport
from .models import CargaEjecucion, Entidad, Localidad, Provincia

_SUFIJOS = {".json", ".jsonl", ".ndjson", ".xml", ".csv", ".tsv", ".txt"}
_MARCA_TEMPORAL = re.compile(r"^\d{14}_")


def _utf8_stdout() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):  # consolas sin soporte
            pass


def _preparar_almacen(reiniciar: bool) -> None:
    settings = get_settings()
    settings.ensure_directories()
    if reiniciar:
        Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)


def _dataset_por_defecto(fuente: str, raiz: Path) -> Path | None:
    """Primer fichero válido de ``data/raw/{fuente}``.

    Se priorizan los nombres estables frente a las copias con marca temporal que
    genera la API de carga.
    """

    carpeta = raiz / fuente
    if not carpeta.is_dir():
        return None
    candidatos = sorted(
        path
        for path in carpeta.iterdir()
        if path.is_file() and path.suffix.lower() in _SUFIJOS
    )
    estables = [path for path in candidatos if not _MARCA_TEMPORAL.match(path.name)]
    return (estables or candidatos or [None])[0]


def _imprimir_reporte(reporte: PipelineReport) -> None:
    errores = [item for item in reporte.incidencias if item.severidad == "error"]
    reparados = [item for item in reporte.incidencias if item.severidad == "reparado"]
    avisos = [item for item in reporte.incidencias if item.severidad == "aviso"]
    print(f"  fichero     : {reporte.fichero}")
    print(f"  registros   : {reporte.total}")
    print(f"  correctos   : {reporte.correctos} (con reparaciones: {reporte.reparados})")
    print(f"  descartados : {reporte.erroneos} (duplicados: {reporte.duplicados})")
    print(
        f"  incidencias : {len(errores)} errores, {len(reparados)} reparaciones, "
        f"{len(avisos)} avisos"
    )
    for incidencia in (errores + reparados)[:5]:
        print(f"    - [{incidencia.severidad}] {incidencia.source_id}: {incidencia.mensaje}")
    if avisos:
        mensajes = list(dict.fromkeys(item.mensaje for item in avisos))
        for mensaje in mensajes[:3]:
            print(f"    - [aviso] {mensaje}")


def _resumen(muestra: int = 0) -> None:
    with SessionLocal() as session:
        print("Almacén de datos")
        for fuente, total in session.execute(
            select(Entidad.fuente, func.count()).group_by(Entidad.fuente).order_by(Entidad.fuente)
        ):
            print(f"  entidades   {fuente:<12} {total}")
        total = session.scalar(select(func.count()).select_from(Entidad)) or 0
        print(f"  entidades   {'total':<12} {total}")
        print(f"  localidades {'':<12} {session.scalar(select(func.count()).select_from(Localidad))}")
        print(f"  provincias  {'':<12} {session.scalar(select(func.count()).select_from(Provincia))}")

        cargas = session.scalars(
            select(CargaEjecucion).order_by(CargaEjecucion.id.desc()).limit(5)
        ).all()
        if cargas:
            print("\nÚltimas cargas")
            for carga in cargas:
                print(
                    f"  #{carga.id:<4} {carga.fuente:<12} {carga.estado:<11} "
                    f"{carga.correctos}/{carga.total} correctos  {Path(carga.fichero).name}"
                )

        if muestra and total:
            fuentes = [
                fuente
                for (fuente,) in session.execute(
                    select(Entidad.fuente).distinct().order_by(Entidad.fuente)
                )
            ]
            por_fuente = max(1, muestra // max(len(fuentes), 1))
            print(f"\nMuestra de entidades (hasta {por_fuente} por fuente)")
            for fuente in fuentes:
                for entidad in session.scalars(
                    select(Entidad)
                    .where(Entidad.fuente == fuente)
                    .order_by(Entidad.id)
                    .limit(por_fuente)
                ):
                    provincia = (
                        entidad.localidad.provincia.nombre if entidad.localidad else "-"
                    )
                    coordenadas = (
                        f"{entidad.latitud:.4f}, {entidad.longitud:.4f}"
                        if entidad.latitud is not None and entidad.longitud is not None
                        else "-"
                    )
                    print(
                        f"  {entidad.fuente:<11} {entidad.nombre[:42]:<42} "
                        f"{provincia:<18} "
                        f"{(entidad.codigo_postal or '-'):<6} {coordenadas}"
                    )


def _construir_trabajos(args: argparse.Namespace) -> list[tuple[str | None, Path]]:
    settings = get_settings()
    trabajos: list[tuple[str | None, Path]] = []

    if args.todas:
        for fuente in FUENTES_SOPORTADAS:
            dataset = _dataset_por_defecto(fuente, settings.raw_data_dir)
            if dataset is None:
                print(f"  [omitida] {fuente}: no hay dataset en data/raw/{fuente}")
                continue
            trabajos.append((fuente, dataset))

    for fichero in args.fichero or []:
        if not fichero.is_file():
            raise FileNotFoundError(f"No existe el fichero: {fichero}")
        trabajos.append((args.fuente, fichero))

    if not trabajos and args.fuente:
        dataset = _dataset_por_defecto(args.fuente, settings.raw_data_dir)
        if dataset is None:
            raise FileNotFoundError(f"No hay dataset en data/raw/{args.fuente}")
        trabajos.append((args.fuente, dataset))

    return trabajos


def main(argv: list[str] | None = None) -> int:
    _utf8_stdout()
    parser = argparse.ArgumentParser(
        prog="python -m app.cli",
        description="ETL de Busquify: carga datasets en el almacén y muestra el informe.",
    )
    parser.add_argument(
        "--fuente",
        choices=FUENTES_SOPORTADAS,
        help="Mapping a aplicar cuando el fichero no permite detectar la fuente.",
    )
    parser.add_argument(
        "--fichero",
        type=Path,
        nargs="+",
        metavar="RUTA",
        help="Uno o varios datasets. Si se omite --fuente se detecta por cabecera.",
    )
    parser.add_argument(
        "--todas",
        action="store_true",
        help="Carga el primer dataset disponible de cada fuente en data/raw/.",
    )
    parser.add_argument(
        "--resumen", action="store_true", help="Muestra el estado del almacén y sale."
    )
    parser.add_argument(
        "--muestra",
        type=int,
        default=0,
        metavar="N",
        help="Añade al resumen una muestra de N entidades del almacén.",
    )
    parser.add_argument(
        "--reiniciar",
        action="store_true",
        help="Vacía el almacén antes de cargar (útil para la demo).",
    )
    args = parser.parse_args(argv)

    _preparar_almacen(args.reiniciar)

    if args.resumen:
        _resumen(args.muestra)
        return 0

    try:
        trabajos = _construir_trabajos(args)
    except FileNotFoundError as exc:
        parser.error(str(exc))

    if not trabajos:
        parser.error(
            "Nada que cargar. Usa --todas, --fichero RUTA o deja el dataset en data/raw/{fuente}/"
        )

    print(f"Almacén: {get_settings().database_url}\n")
    for fuente, path in trabajos:
        if fuente is None:
            try:
                fuente = detect_fuente(path)
            except ValueError as exc:
                parser.error(str(exc))
        print(f"[{fuente}] {path.name}")
        with SessionLocal() as session:
            reporte = run_pipeline(session, fuente, path)
        _imprimir_reporte(reporte)
        print()

    _resumen(args.muestra)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
