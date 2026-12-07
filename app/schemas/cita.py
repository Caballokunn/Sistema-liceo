from datetime import datetime
from typing import Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

EstadoCita = Literal["programada", "completada", "cancelada", "reagendada"]


def _validarRangoHoras(hora_inicio: datetime, hora_fin: datetime) -> None:
    try:
        valido = hora_fin > hora_inicio
    except TypeError as exc:
        raise ValueError("hora_inicio y hora_fin deben usar la misma zona horaria") from exc
    if not valido:
        raise ValueError("hora_fin debe ser posterior a hora_inicio")


class ParticipanteCitaIn(BaseModel):
    usuario_id: UUID
    rol_en_cita: Optional[str] = Field(None, max_length=50)
    asiste: Optional[bool] = Field(
        None,
        description=(
            "Asistencia confirmada por el participante. Si se omite al "
            "actualizar la cita, se conserva el valor existente."
        ),
    )


class ConfirmarAsistenciaIn(BaseModel):
    asiste: bool = Field(
        True,
        description=(
            "true confirma la asistencia del usuario autenticado; false la "
            "retira."
        ),
    )


class ParticipanteCitaOut(BaseModel):
    usuario_id: UUID
    nombre: str
    apellido1: str
    rut: str
    rol_en_cita: Optional[str] = None
    asiste: bool


class DatosCitaIn(BaseModel):
    """Datos de la cita sin la solicitud asociada.

    Se reutiliza al crear una cita directamente y al aprobar/modificar una
    solicitud de agendamiento.
    """

    modalidad: Optional[str] = Field(None, max_length=20, examples=["presencial", "virtual"])
    url_reunion: Optional[str] = Field(None, max_length=500)
    hora_inicio: datetime
    hora_fin: datetime
    estado: EstadoCita = "programada"
    participantes: list[ParticipanteCitaIn] = []

    @model_validator(mode="after")
    def validar_horas(self):
        _validarRangoHoras(self.hora_inicio, self.hora_fin)
        return self


class CrearCitaIn(DatosCitaIn):
    solicitud_id: UUID


class ActualizarCitaIn(BaseModel):
    modalidad: Optional[str] = Field(None, max_length=20)
    url_reunion: Optional[str] = Field(None, max_length=500)
    hora_inicio: Optional[datetime] = None
    hora_fin: Optional[datetime] = None
    estado: Optional[EstadoCita] = None
    participantes: Optional[list[ParticipanteCitaIn]] = None

    @model_validator(mode="after")
    def validar_horas(self):
        if self.hora_inicio is not None and self.hora_fin is not None:
            _validarRangoHoras(self.hora_inicio, self.hora_fin)
        return self


class ObtenerCitaOut(BaseModel):
    id: int
    solicitud_id: UUID
    solicitante_id: Optional[UUID] = None
    solicitante_nombre: Optional[str] = None
    modalidad: Optional[str] = None
    url_reunion: Optional[str] = None
    hora_inicio: datetime
    hora_fin: datetime
    estado: EstadoCita
    participantes: list[ParticipanteCitaOut] = []


class ReagendarCitaIn(BaseModel):
    """Datos con los que se crea la nueva solicitud al reagendar una cita."""

    motivo_detallado: str = Field(..., min_length=3)
    gravedad: Optional[str] = Field(None, max_length=20)
    modalidad: Optional[str] = Field(None, max_length=20)
