"""Utilidades de línea de comandos para preparar y enseñar la carga.

Desde la carpeta backend/:
    python -m app.cli reiniciar                 Vacía el almacén y carga los tres datasets de data/raw/
    python -m app.cli cargar <fuente> <fichero> Carga un fichero e imprime su informe (p. ej. los de data/pruebas/)

Con GEOCODIFICACION_ACTIVA=false no se abre el navegador del scraper Selenium (solo se usa la caché).
"""

import argparse
import sys
from collections import Counter
from pathlib import Path

from .config import get_settings
from .db import Base, SessionLocal, engine, migrate_schema
from .etl.pipeline import FUENTES_SOPORTADAS, run_pipeline
from .etl.report import PipelineReport

DATASETS = {
    "canarias": "canarias/datos-abiertos-csv-segundo-trimestre26.json",
    "catalunya": "catalunya/Entitats_ONGD_pretty.xml",
    "valenciana": "valenciana/entidades_CV.csv",
}


def imprimir(informe: PipelineReport, detalle: bool) -> None:
    print(f"\n=== {informe.fuente}: {informe.fichero}")
    print(f"    total={informe.total}  correctos={informe.correctos}  reparados={informe.reparados}  "
          f"erróneos={informe.erroneos}  duplicados={informe.duplicados}")
    cuadra = informe.total == informe.correctos + informe.erroneos + informe.duplicados
    print(f"    total = correctos + erróneos + duplicados -> {'cuadra' if cuadra else 'NO CUADRA'}")
    resumen = Counter((i.severidad, i.campo) for i in informe.incidencias)
    for (severidad, campo), n in sorted(resumen.items()):
        print(f"    {severidad:9} {campo or '-':15} {n}")
    if detalle:
        print()
        for i in informe.incidencias:
            print(f"    [{i.severidad:8}] {i.source_id or '-':16} {i.campo or '-':14} {i.mensaje}")


def reiniciar(detalle: bool) -> None:
    raw = get_settings().raw_data_dir
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    migrate_schema()
    print("Almacén vaciado.")
    with SessionLocal() as sesion:
        for fuente, relativo in DATASETS.items():
            ruta = raw / relativo
            if not ruta.is_file():
                print(f"\n!!! No existe {ruta}: se salta {fuente}")
                continue
            imprimir(run_pipeline(sesion, fuente, ruta), detalle)


def cargar(fuente: str, fichero: Path) -> None:
    with SessionLocal() as sesion:
        Base.metadata.create_all(bind=engine)
        imprimir(run_pipeline(sesion, fuente, fichero), detalle=True)


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m app.cli", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="orden", required=True)
    p = sub.add_parser("reiniciar", help="vacía el almacén y carga los tres datasets")
    p.add_argument("--detalle", action="store_true", help="lista todas las incidencias")
    p = sub.add_parser("cargar", help="carga un fichero e imprime su informe")
    p.add_argument("fuente", choices=FUENTES_SOPORTADAS)
    p.add_argument("fichero", type=Path)
    args = parser.parse_args()

    if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")  # tildes en la consola de Windows
    if args.orden == "reiniciar":
        reiniciar(args.detalle)
    else:
        cargar(args.fuente, args.fichero)


if __name__ == "__main__":
    main()
