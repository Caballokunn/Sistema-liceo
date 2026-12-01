from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from app.database import get_conn
from app.schemas.reporte import (
    ActualizarReporteIn,
    CrearReporteIn,
    EstadoReporte,
    EvaluarReporteIn,
    GravedadReporte,
    ObtenerReporteOut,
    ReportePorGravedadOut,
)
from app.services.auth import get_current_user
from app.services.reporte import (
    actualizarReporte,
    crearReporte,
    eliminarReporte,
    evaluarReporte,
    listarReportes,
    listarReportesPorGravedad,
    obtenerReportePorId,
)

router = APIRouter(prefix="/reportes", tags=["reportes"])


@router.get("/", response_model=list[ObtenerReporteOut])
def listar(
    estado: Optional[EstadoReporte] = Query(None),
    gravedad: Optional[GravedadReporte] = Query(None),
    conn=Depends(get_conn),
):
    return listarReportes(conn, estado=estado, gravedad=gravedad)


@router.get("/por-gravedad", response_model=list[ReportePorGravedadOut])
def por_gravedad(
    estado: Optional[EstadoReporte] = Query(None),
    conn=Depends(get_conn),
):
    """Reportes agrupados de mayor a menor gravedad (crítica, alta, media, baja)."""
    return listarReportesPorGravedad(conn, estado=estado)


@router.get("/{id}", response_model=ObtenerReporteOut)
def obtener(id: int, conn=Depends(get_conn)):
    data = obtenerReportePorId(id, conn)
    if not data:
        raise HTTPException(status_code=404, detail="Reporte no encontrado")
    return data


@router.post("/crear", response_model=ObtenerReporteOut)
def crear(reporte: CrearReporteIn, conn=Depends(get_conn)):
    nuevo = crearReporte(reporte.model_dump(), conn)
    if not nuevo:
        raise HTTPException(status_code=400, detail="Error al crear el reporte")
    return nuevo


@router.patch("/actualizar/{id}", response_model=str)
def actualizar(id: int, reporte: ActualizarReporteIn, conn=Depends(get_conn)):
    status = actualizarReporte(id, reporte.model_dump(), conn)
    if not status:
        raise HTTPException(
            status_code=400,
            detail="Error al actualizar el reporte o sin cambios",
        )
    return "Reporte actualizado exitosamente"


@router.patch("/{id}/evaluar", response_model=ObtenerReporteOut)
def evaluar(
    id: int,
    body: EvaluarReporteIn,
    conn=Depends(get_conn),
    _usuario=Depends(get_current_user),
):
    """Registra la evaluación del encargado sobre un reporte generado por el chat."""
    reporte = evaluarReporte(id, body.model_dump(), conn)
    if not reporte:
        raise HTTPException(status_code=404, detail="Reporte no encontrado")
    return reporte


@router.delete("/eliminar/{id}", response_model=str)
def eliminar(id: int, conn=Depends(get_conn)):
    status = eliminarReporte(id, conn)
    if not status:
        raise HTTPException(status_code=400, detail="Error al eliminar el reporte")
    return "Reporte eliminado exitosamente"
