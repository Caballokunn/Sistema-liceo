from datetime import datetime
from typing import Literal, Optional
from uuid import UUID
from pydantic import BaseModel, Field

TipoReporte = Literal["alerta", "denuncia", "otro"]
GravedadReporte = Literal["baja", "media", "alta", "critica"]
EstadoReporte = Literal["Nuevo", "En revision", "Evaluado"]


class CrearReporteIn(BaseModel):
    tipo: TipoReporte
    emisor: Optional[UUID] = None
    gravedad: GravedadReporte
    descripcion: str


class ActualizarReporteIn(BaseModel):
    tipo: Optional[TipoReporte] = None
    emisor: Optional[UUID] = None
    gravedad: Optional[GravedadReporte] = None
    descripcion: Optional[str] = None
    estado: Optional[EstadoReporte] = None


class ObtenerReporteOut(BaseModel):
    id: int
    tipo: TipoReporte
    emisor: Optional[UUID] = None
    gravedad: GravedadReporte
    descripcion: str
    estado: EstadoReporte
    fecha_creacion: datetime
