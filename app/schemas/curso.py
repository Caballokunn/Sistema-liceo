from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field


class CrearCursoIn(BaseModel):
    categoria: str = Field(..., max_length=100)
    nivel: str = Field(..., max_length=50)
    profesor_jefe_id: Optional[UUID] = Field(
        None,
        description="Usuario con rol docente que será profesor jefe del curso.",
    )


class ActualizarCursoIn(BaseModel):
    categoria: Optional[str] = Field(None, max_length=100)
    nivel: Optional[str] = Field(None, max_length=50)
    profesor_jefe_id: Optional[UUID] = Field(
        None,
        description=(
            "Nuevo profesor jefe (debe ser docente). Enviar null para "
            "dejar el curso sin profesor jefe."
        ),
    )


class AgregarEstudianteCursoIn(BaseModel):
    estudiante_id: UUID = Field(
        ...,
        description="Usuario con rol estudiante que se vinculará al curso.",
    )
    apoderado_id: Optional[UUID] = Field(
        None,
        description=(
            "Usuario con rol apoderado responsable del estudiante. Es "
            "obligatorio si el estudiante aún no tiene ficha en "
            "estudiante_detalles; si ya la tiene, se conserva la actual."
        ),
    )
    vinculo_apoderado: Optional[str] = Field(
        None,
        max_length=50,
        description=(
            "Vínculo del apoderado (madre, padre, tutor, etc.). Si no se "
            "envía y el estudiante ya tiene ficha, se conserva el actual."
        ),
    )


class ObtenerCursoOut(BaseModel):
    id: int
    categoria: str
    nivel: str
    profesor_jefe_id: Optional[UUID] = None
    profesor_jefe_nombre: Optional[str] = None
