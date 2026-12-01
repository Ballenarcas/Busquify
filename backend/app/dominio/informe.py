from dataclasses import dataclass, field
from typing import Literal

Severidad = Literal["reparado", "aviso", "error"]
Estado = Literal["insertado", "rechazado"]


@dataclass
class Incidencia:
    mensaje: str
    severidad: Severidad = "error"
    source_id: str | None = None
    campo: str | None = None


@dataclass
class ResultadoRegistro:
    """Qué ha pasado con un registro del fichero. Sirve para el informe de carga detallado."""
    source_id: str | None
    nombre: str | None
    estado: Estado
    incidencias: list[Incidencia] = field(default_factory=list)


@dataclass
class PipelineReport:
    fuente: str
    fichero: str
    total: int = 0
    correctos: int = 0
    reparados: int = 0
    erroneos: int = 0
    duplicados: int = 0
    incidencias: list[Incidencia] = field(default_factory=list)
    registros: list[ResultadoRegistro] = field(default_factory=list)
    ejecucion_id: int | None = None

    def add(
        self,
        mensaje: str,
        severidad: Severidad = "error",
        source_id: str | None = None,
        campo: str | None = None,
    ) -> None:
        self.incidencias.append(
            Incidencia(mensaje=mensaje, severidad=severidad, source_id=source_id, campo=campo)
        )
