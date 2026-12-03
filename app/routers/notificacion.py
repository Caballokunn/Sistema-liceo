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
from app.services.permisos import (
    get_current_user_context,
    require_admin_or_convivencia,
    requiere_propietario_o_personal,
)


router = APIRouter(
    prefix="/notificaciones",
    tags=["notificaciones"],
    dependencies=[Depends(get_current_user_context)],
)


@router.get("/", response_model=list[ObtenerNotificacionOut])
def listar(
    receptor_id: UUID | None = Query(None),
    leido: bool | None = Query(None),
    tipo_notificacion: str | None = Query(None),
    conn=Depends(get_conn),
    usuario=Depends(get_current_user_context),
):
    if usuario["categoria"] in {"administrador", "convivencia"}:
        receptor_filtro = receptor_id
    else:
        receptor_filtro = usuario["id"]
    return listarNotificaciones(
        conn,
        receptor_id=receptor_filtro,
        leido=leido,
        tipo_notificacion=tipo_notificacion,
    )


@router.get("/{id}", response_model=ObtenerNotificacionOut)
def obtener(
    id: int,
    conn=Depends(get_conn),
    usuario=Depends(get_current_user_context),
):
    data = obtenerNotificacionPorId(id, conn)
    if not data:
        raise HTTPException(status_code=404, detail="Notificacion no encontrada")
    requiere_propietario_o_personal(usuario, data["receptor_id"], personal=())
    return data


@router.post(
    "/crear",
    response_model=ObtenerNotificacionOut,
    dependencies=[Depends(require_admin_or_convivencia)],
)
def crear(body: CrearNotificacionIn, conn=Depends(get_conn)):
    data = crearNotificacion(body.model_dump(), conn)
    if not data:
        raise HTTPException(status_code=400, detail="Error al crear la notificacion")
    return data


@router.patch(
    "/actualizar/{id}",
    response_model=ObtenerNotificacionOut,
    dependencies=[Depends(require_admin_or_convivencia)],
)
def actualizar(id: int, body: ActualizarNotificacionIn, conn=Depends(get_conn)):
    data = actualizarNotificacion(id, body.model_dump(), conn)
    if not data:
        raise HTTPException(status_code=400, detail="Notificacion no encontrada o sin cambios")
    return data


@router.patch("/{id}/leida", response_model=ObtenerNotificacionOut)
def marcar_leida(
    id: int,
    leido: bool = Query(True),
    conn=Depends(get_conn),
    usuario=Depends(get_current_user_context),
):
    existente = obtenerNotificacionPorId(id, conn)
    if not existente:
        raise HTTPException(status_code=404, detail="Notificacion no encontrada")
    requiere_propietario_o_personal(
        usuario,
        existente["receptor_id"],
        personal=(),
    )
    data = marcarNotificacionLeida(id, leido, conn)
    if not data:
        raise HTTPException(status_code=404, detail="Notificacion no encontrada")
    return data


@router.delete(
    "/eliminar/{id}",
    response_model=str,
    dependencies=[Depends(require_admin_or_convivencia)],
)
def eliminar(id: int, conn=Depends(get_conn)):
    if not eliminarNotificacion(id, conn):
        raise HTTPException(status_code=404, detail="Notificacion no encontrada")
    return "Notificacion eliminada exitosamente"
