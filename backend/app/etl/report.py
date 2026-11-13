from dataclasses import dataclass, field
from typing import Literal

Severidad = Literal["reparado", "aviso", "error"]


@dataclass
class Incidencia:
    mensaje: str
    severidad: Severidad = "error"
    source_id: str | None = None
    campo: str | None = None


@dataclass
class PipelineReport:
    fuente: str
    fichero: str
    total: int = 0
    correctos: int = 0
    reparados: int = 0
    erroneos: int = 0
    duplicados: int = 0  # incluidos en erroneos
    incidencias: list[Incidencia] = field(default_factory=list)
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
