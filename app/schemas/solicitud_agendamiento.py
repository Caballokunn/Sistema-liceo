from datetime import date, datetime, time
from typing import Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from app.schemas.cita import ObtenerCitaOut

EstadoSolicitud = Literal[
    "no_publicada",
    "pendiente",
    "aprobada",
    "rechazada",
    "modificada",
]
DecisionSolicitud = Literal["aprobar", "modificar", "rechazar"]


class CrearSolicitudIn(BaseModel):
    solicitante_id: UUID
    tipo_solicitud: str = Field(
        ...,
        max_length=50,
        examples=["cita_convivencia", "reagendamiento"],
    )
    solicitud_inicial: Optional[UUID] = None
    motivo_detallado: Optional[str] = None
    gravedad: Optional[str] = Field(None, max_length=20)
    modalidad: Optional[str] = Field(None, max_length=20)
    estado: Literal["no_publicada", "pendiente"] = Field(
        default="no_publicada",
        description=(
            "Una solicitud 'no_publicada' queda oculta en el listado general y "
            "puede editarse antes de confirmarla; luego se publica."
        ),
    )


class ActualizarSolicitudIn(BaseModel):
    tipo_solicitud: Optional[str] = Field(None, max_length=50)
    solicitud_inicial: Optional[UUID] = None
    motivo_detallado: Optional[str] = None
    gravedad: Optional[str] = Field(None, max_length=20)
    modalidad: Optional[str] = Field(None, max_length=20)


class ResponderSolicitudIn(BaseModel):
    decision: DecisionSolicitud = Field(
        ...,
        description=(
            "aprobar: acepta la solicitud y crea la cita con la fecha, hora y "
            "duración indicadas. modificar: igual que aprobar, pero deja la "
            "solicitud en estado 'modificada'. rechazar: cierra la solicitud "
            "sin cita."
        ),
    )
    encargado_id: UUID = Field(
        ...,
        description="Usuario que responde; debe pertenecer a Convivencia Escolar.",
    )
    fecha: Optional[date] = None
    hora_inicio: Optional[time] = None
    duracion_minutos: Optional[int] = Field(None, gt=0, le=480)
    modalidad: Optional[str] = Field(None, max_length=20)
    url_reunion: Optional[str] = Field(None, max_length=500)

    @model_validator(mode="after")
    def validar_horario(self):
        if self.decision in ("aprobar", "modificar") and (
            self.fecha is None
            or self.hora_inicio is None
            or self.duracion_minutos is None
        ):
            raise ValueError(
                "Para aprobar o modificar debe enviar fecha, hora_inicio y "
                "duracion_minutos"
            )
        return self


class ObtenerSolicitudOut(BaseModel):
    id: UUID
    solicitante_id: UUID
    solicitante_nombre: Optional[str] = None
    tipo_solicitud: str
    solicitud_inicial: Optional[UUID] = None
    motivo_detallado: Optional[str] = None
    gravedad: Optional[str] = None
    estado: EstadoSolicitud
    modalidad: Optional[str] = None
    fecha_creacion: datetime
    citas: list[ObtenerCitaOut] = []


class ResponderSolicitudOut(BaseModel):
    mensaje: str
    solicitud: ObtenerSolicitudOut
    cita: Optional[ObtenerCitaOut] = None


class ReagendarCitaOut(BaseModel):
    mensaje: str
    cita_anterior: ObtenerCitaOut
    solicitud: ObtenerSolicitudOut
