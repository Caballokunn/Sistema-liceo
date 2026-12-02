from fastapi import APIRouter, Depends, HTTPException, Query
from uuid import UUID

from app.database import get_conn
from app.schemas.notificacion import (
    ActualizarNotificacionIn,
    CrearNotificacionIn,
    ObtenerNotificacionOut,
)
from app.services.notificacion import (
    actualizarNotificacion,
    crearNotificacion,
    eliminarNotificacion,
    listarNotificaciones,
    marcarNotificacionLeida,
    obtenerNotificacionPorId,
)


router = APIRouter(prefix="/notificaciones", tags=["notificaciones"])


@router.get("/", response_model=list[ObtenerNotificacionOut])
def listar(
    receptor_id: UUID | None = Query(None),
    leido: bool | None = Query(None),
    tipo_notificacion: str | None = Query(None),
    conn=Depends(get_conn),
):
    return listarNotificaciones(
        conn,
        receptor_id=receptor_id,
        leido=leido,
        tipo_notificacion=tipo_notificacion,
    )


@router.get("/{id}", response_model=ObtenerNotificacionOut)
def obtener(id: int, conn=Depends(get_conn)):
    data = obtenerNotificacionPorId(id, conn)
    if not data:
        raise HTTPException(status_code=404, detail="Notificacion no encontrada")
    return data


@router.post("/crear", response_model=ObtenerNotificacionOut)
def crear(body: CrearNotificacionIn, conn=Depends(get_conn)):
    data = crearNotificacion(body.model_dump(), conn)
    if not data:
        raise HTTPException(status_code=400, detail="Error al crear la notificacion")
    return data


@router.patch("/actualizar/{id}", response_model=ObtenerNotificacionOut)
def actualizar(id: int, body: ActualizarNotificacionIn, conn=Depends(get_conn)):
    data = actualizarNotificacion(id, body.model_dump(), conn)
    if not data:
        raise HTTPException(status_code=400, detail="Notificacion no encontrada o sin cambios")
    return data


@router.patch("/{id}/leida", response_model=ObtenerNotificacionOut)
def marcar_leida(id: int, leido: bool = Query(True), conn=Depends(get_conn)):
    data = marcarNotificacionLeida(id, leido, conn)
    if not data:
        raise HTTPException(status_code=404, detail="Notificacion no encontrada")
    return data


@router.delete("/eliminar/{id}", response_model=str)
def eliminar(id: int, conn=Depends(get_conn)):
    if not eliminarNotificacion(id, conn):
        raise HTTPException(status_code=404, detail="Notificacion no encontrada")
    return "Notificacion eliminada exitosamente"
