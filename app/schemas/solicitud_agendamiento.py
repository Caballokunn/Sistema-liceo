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
        default="pendiente",
        description=(
            "Por defecto la solicitud se publica de inmediato en estado "
            "'pendiente'. El chat puede enviar 'no_publicada' para crear un "
            "borrador preliminar que queda oculto y se confirma después con "
            "POST /solicitudes-agendamiento/{id}/publicar."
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
    solicitante_rut: Optional[str] = None
    solicitante_rol: Optional[str] = None
    solicitante_categoria: Optional[str] = Field(
        None,
        description=(
            "Categoría derivada del solicitante (apoderado, estudiante, etc.), "
            "para presentar la solicitud como un justificativo."
        ),
    )
    tipo_solicitud: str
    solicitud_inicial: Optional[UUID] = None
    motivo_detallado: Optional[str] = None
    gravedad: Optional[str] = None
    estado: EstadoSolicitud
    modalidad: Optional[str] = None
    fecha_creacion: datetime
    citas: list[ObtenerCitaOut] = []


class ComprobanteSolicitudOut(BaseModel):
    """Comprobante que recibe el solicitante al crear una solicitud."""

    id: UUID
    fecha_creacion: datetime
    estado: EstadoSolicitud


class CrearSolicitudOut(BaseModel):
    mensaje: str
    comprobante: ComprobanteSolicitudOut
    solicitud: ObtenerSolicitudOut


class ResponderSolicitudOut(BaseModel):
    mensaje: str
    solicitud: ObtenerSolicitudOut
    cita: Optional[ObtenerCitaOut] = None


class ReagendarCitaOut(BaseModel):
    mensaje: str
    cita_anterior: ObtenerCitaOut
    solicitud: ObtenerSolicitudOut
