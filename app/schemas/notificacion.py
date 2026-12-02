from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


EstadoEnvio = Literal["pendiente", "enviado", "fallido"]


class CrearNotificacionIn(BaseModel):
    receptor_id: UUID
    correo_receptor: str | None = Field(default=None, max_length=150)
    tipo_notificacion: str = Field(min_length=1, max_length=50)
    titulo: str = Field(min_length=1, max_length=200)
    mensaje: str | None = Field(default=None, max_length=1000)
    leido: bool = False
    estado_envio: EstadoEnvio = "pendiente"


class ActualizarNotificacionIn(BaseModel):
    correo_receptor: str | None = Field(default=None, max_length=150)
    tipo_notificacion: str | None = Field(default=None, min_length=1, max_length=50)
    titulo: str | None = Field(default=None, min_length=1, max_length=200)
    mensaje: str | None = Field(default=None, max_length=1000)
    leido: bool | None = None
    estado_envio: EstadoEnvio | None = None


class ObtenerNotificacionOut(BaseModel):
    id: int
    receptor_id: UUID
    receptor_nombre: str | None = None
    correo_receptor: str | None = None
    tipo_notificacion: str
    titulo: str
    mensaje: str | None = None
    leido: bool
    estado_envio: EstadoEnvio
    fecha_creacion: datetime
