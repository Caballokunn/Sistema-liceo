from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field


class EstudianteDetalleOut(BaseModel):
    estudiante_id: UUID
    nombre: str
    apellido1: str
    apellido2: Optional[str] = None
    rut: str
    correo: Optional[str] = None
    curso_id: int
    categoria: str
    nivel: str
    apoderado_id: UUID
    apoderado_nombre: Optional[str] = None
    apoderado_correo: Optional[str] = None
    vinculo_apoderado: Optional[str] = None


class ActualizarEstudianteIn(BaseModel):
    apoderado_id: Optional[UUID] = Field(
        None,
        description="Nuevo apoderado del estudiante (debe tener rol apoderado).",
    )
    vinculo_apoderado: Optional[str] = Field(
        None,
        max_length=50,
        description=(
            "Vínculo con el apoderado (por ejemplo, madre, padre, tutor). "
            "Enviar null para dejarlo vacío."
        ),
    )
