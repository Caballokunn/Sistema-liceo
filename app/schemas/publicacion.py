from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class AudienciaOut(BaseModel):
    id: int
    nombre: str


class CrearPublicacionIn(BaseModel):
    autor_id: UUID
    titulo: str = Field(min_length=1, max_length=200)
    contenido: str | None = None
    imagen_url: str | None = Field(default=None, max_length=500)
    categoria: str | None = Field(default=None, max_length=50)
    publicado: bool = False
    audiencias_ids: list[int] = Field(default_factory=list)


class ActualizarPublicacionIn(BaseModel):
    titulo: str | None = Field(default=None, min_length=1, max_length=200)
    contenido: str | None = None
    imagen_url: str | None = Field(default=None, max_length=500)
    categoria: str | None = Field(default=None, max_length=50)
    publicado: bool | None = None
    audiencias_ids: list[int] | None = None


class ObtenerPublicacionOut(BaseModel):
    id: UUID
    autor_id: UUID
    autor_nombre: str | None = None
    titulo: str
    contenido: str | None = None
    imagen_url: str | None = None
    categoria: str | None = None
    publicado: bool
    fecha_creacion: datetime
    fecha_actualizacion: datetime | None = None
    audiencias: list[AudienciaOut] = Field(default_factory=list)
