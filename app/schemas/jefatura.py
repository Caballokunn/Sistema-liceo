from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel


class EstudianteJefaturaOut(BaseModel):
    estudiante_id: UUID
    nombre: str
    apellido1: str
    rut: str
    curso_id: int
    categoria: str
    nivel: str


class TrazabilidadCasoOut(BaseModel):
    """Resumen de caso para el profesor jefe, sin datos confidenciales.

    No incluye descripción, participantes ni adjuntos. Solo el resumen,
    la unidad responsable y el estado en la máquina de estados.
    """

    caso_id: int
    folio: str
    resumen: str
    tipo_caso: str
    prioridad: str
    departamento_nombre: Optional[str] = None
    estado: str
    fecha_creacion: datetime
