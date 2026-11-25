"""Utilidades de línea de comandos para preparar y enseñar la carga.

Desde la carpeta backend/:
    python -m app.cli reiniciar                 Vacía el almacén y carga los tres datasets de data/raw/
    python -m app.cli cargar <fuente> <fichero> Carga un fichero e imprime su informe (p. ej. los de data/pruebas/)
    python -m app.cli exportar <fuente> <fichero> <carpeta>
                                                Carga el fichero en una BD vacía nueva y escribe en <carpeta>
                                                Informe_XXX.txt y Datos_XXX.txt (instrucciones PostDemo)

Necesita los servicios en marcha (python -m app.lanzador): los wrappers sirven los datos y el
conversor las coordenadas. Con GEOCODIFICACION_ACTIVA=false no se abre el navegador para geocodificar (solo se usa la caché).
"""

import argparse
import sys
from collections import Counter
from pathlib import Path

from . import composicion
from .aplicacion.cargar import FUENTES_SOPORTADAS
from .config import get_settings
from .dominio.informe import PipelineReport
from .infraestructura.persistencia import modelos  # noqa: F401 - registra las tablas
from .infraestructura.persistencia.db import Base, SessionLocal, engine, migrate_schema
from .servicios.wrappers import DATASETS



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
            imprimir(composicion.cargar(sesion, fuente), detalle)  # el wrapper sirve su dataset


def cargar(fuente: str, fichero: Path) -> None:
    with SessionLocal() as sesion:
        Base.metadata.create_all(bind=engine)
        imprimir(composicion.cargar(sesion, fuente, fichero), detalle=True)


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m app.cli", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="orden", required=True)
    p = sub.add_parser("reiniciar", help="vacía el almacén y carga los tres datasets")
    p.add_argument("--detalle", action="store_true", help="lista todas las incidencias")
    p = sub.add_parser("cargar", help="carga un fichero e imprime su informe")
    p.add_argument("fuente", choices=FUENTES_SOPORTADAS)
    p.add_argument("fichero", type=Path)
    p = sub.add_parser("exportar", help="BD vacía + carga + Informe_XXX.txt y Datos_XXX.txt")
    p.add_argument("fuente", choices=FUENTES_SOPORTADAS)
    p.add_argument("fichero", type=Path)
    p.add_argument("carpeta", type=Path)
    args = parser.parse_args()

    if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")  # tildes en la consola de Windows
    if args.orden == "reiniciar":
        reiniciar(args.detalle)
    elif args.orden == "exportar":
        from .interfaces.exportar import exportar
        imprimir(exportar(args.fuente, args.fichero, args.carpeta), detalle=False)
    else:
        cargar(args.fuente, args.fichero)


if __name__ == "__main__":
    main()
