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
    consulta_id: Optional[UUID] = None


class ActualizarReporteIn(BaseModel):
    tipo: Optional[TipoReporte] = None
    emisor: Optional[UUID] = None
    gravedad: Optional[GravedadReporte] = None
    descripcion: Optional[str] = None
    estado: Optional[EstadoReporte] = None


class EvaluarReporteIn(BaseModel):
    """Evaluación que realiza el encargado sobre un reporte generado por el chat."""

    estado: EstadoReporte = "Evaluado"
    gravedad: Optional[GravedadReporte] = Field(
        default=None,
        description="Permite al encargado confirmar o corregir la gravedad estimada.",
    )


class ObtenerReporteOut(BaseModel):
    id: int
    tipo: TipoReporte
    emisor: Optional[UUID] = None
    gravedad: Optional[GravedadReporte] = None
    descripcion: Optional[str] = None
    estado: EstadoReporte
    consulta_id: Optional[UUID] = None
    fecha_evaluacion: Optional[datetime] = None
    fecha_creacion: datetime


class ReportePorGravedadOut(BaseModel):
    gravedad: GravedadReporte
    total: int
    reportes: list[ObtenerReporteOut]
