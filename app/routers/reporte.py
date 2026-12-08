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
from app.services.permisos import (
    get_current_user_context,
    require_convivencia,
    requiere_propietario_o_personal,
)
from app.services.reporte import (
    actualizarReporte,
    crearReporte,
    eliminarReporte,
    evaluarReporte,
    listarReportes,
    listarReportesPorGravedad,
    obtenerReportePorId,
)

router = APIRouter(
    prefix="/reportes",
    tags=["reportes"],
    dependencies=[Depends(get_current_user_context)],
)


@router.get("/", response_model=list[ObtenerReporteOut])
def listar(
    estado: Optional[EstadoReporte] = Query(None),
    gravedad: Optional[GravedadReporte] = Query(None),
    conn=Depends(get_conn),
    usuario=Depends(get_current_user_context),
):
    if usuario["categoria"] == "convivencia" or usuario["categoria"] == "administrador":
        emisor_id = None
    elif usuario["categoria"] in {"apoderado", "estudiante"}:
        emisor_id = usuario["id"]
    else:
        raise HTTPException(status_code=403, detail="No tienes permisos para ver reportes")
    return listarReportes(
        conn,
        estado=estado,
        gravedad=gravedad,
        emisor_id=emisor_id,
    )


@router.get("/por-gravedad", response_model=list[ReportePorGravedadOut])
def por_gravedad(
    estado: Optional[EstadoReporte] = Query(None),
    conn=Depends(get_conn),
    usuario=Depends(get_current_user_context),
):
    """Reportes agrupados de mayor a menor gravedad (crítica, alta, media, baja)."""
    if usuario["categoria"] == "convivencia" or usuario["categoria"] == "administrador":
        emisor_id = None
    elif usuario["categoria"] in {"apoderado", "estudiante"}:
        emisor_id = usuario["id"]
    else:
        raise HTTPException(status_code=403, detail="No tienes permisos para ver reportes")
    return listarReportesPorGravedad(conn, estado=estado, emisor_id=emisor_id)


@router.get("/{id}", response_model=ObtenerReporteOut)
def obtener(
    id: int,
    conn=Depends(get_conn),
    usuario=Depends(get_current_user_context),
):
    data = obtenerReportePorId(id, conn)
    if not data:
        raise HTTPException(status_code=404, detail="Reporte no encontrado")
    requiere_propietario_o_personal(
        usuario,
        data["emisor"],
        personal=("convivencia","administrador"),
    )
    return data


@router.post("/crear", response_model=ObtenerReporteOut)
def crear(
    reporte: CrearReporteIn,
    conn=Depends(get_conn),
    usuario=Depends(get_current_user_context),
):
    if usuario["categoria"] not in {"convivencia", "administrador", "apoderado", "estudiante"}:
        raise HTTPException(status_code=403, detail="No tienes permisos para crear reportes")
    datos = reporte.model_dump()
    datos["emisor"] = usuario["id"]
    nuevo = crearReporte(datos, conn)
    if not nuevo:
        raise HTTPException(status_code=400, detail="Error al crear el reporte")
    return nuevo


@router.patch(
    "/actualizar/{id}",
    response_model=str,
    dependencies=[Depends(require_convivencia)],
)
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
    _usuario=Depends(require_convivencia),
):
    """Registra la evaluación del encargado sobre un reporte generado por el chat."""
    reporte = evaluarReporte(id, body.model_dump(), conn)
    if not reporte:
        raise HTTPException(status_code=404, detail="Reporte no encontrado")
    return reporte


@router.delete(
    "/eliminar/{id}",
    response_model=str,
    dependencies=[Depends(require_convivencia)],
)
def eliminar(id: int, conn=Depends(get_conn)):
    status = eliminarReporte(id, conn)
    if not status:
        raise HTTPException(status_code=400, detail="Error al eliminar el reporte")
    return "Reporte eliminado exitosamente"
