from datetime import date
from typing import Optional
from uuid import UUID

from pydantic import BaseModel

from app.schemas.cita import ObtenerCitaOut


class DiaAgendaOut(BaseModel):
    fecha: date
    total: int
    citas: list[ObtenerCitaOut]


class AgendaOut(BaseModel):
    encargado_id: UUID
    encargado_nombre: str
    departamento: str
    desde: Optional[date] = None
    hasta: Optional[date] = None
    total: int
    dias: list[DiaAgendaOut]
