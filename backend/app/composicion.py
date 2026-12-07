"""Raíz de composición: el único sitio que conecta los puertos con sus implementaciones.

Las APIs (api_busqueda.py, api_carga.py), la CLI (cli.py) y los tests piden aquí los casos de uso ya montados.
"""

from pathlib import Path

from sqlalchemy.orm import Session

from .aplicacion.cargar import cargar_fuente
from .config import get_settings
from .dominio.informe import PipelineReport
from .infraestructura.clasificador_ambito import get_clasificador
from .infraestructura.http import ConversorHTTP, WrappersHTTP
from .infraestructura.persistencia.almacen import AlmacenSQL


def cargar(session: Session, fuente: str, fichero: Path | None = None, clasificador=None) -> PipelineReport:
    """Carga una fuente: wrapper (HTTP) -> extractor -> almacén SQL, con conversor e IA."""
    return cargar_fuente(
        fuente, fichero,
        origen=WrappersHTTP(),
        almacen=AlmacenSQL(session),
        conversor=ConversorHTTP(),
        clasificador=clasificador or get_clasificador(),
        exigir_criterios=get_settings().exigir_criterios_busqueda,
    )
