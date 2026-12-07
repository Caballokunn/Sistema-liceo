from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query

from app.database import get_conn
from app.schemas.solicitud_agendamiento import (
    ActualizarSolicitudIn,
    CrearSolicitudIn,
    CrearSolicitudOut,
    EstadoSolicitud,
    ObtenerSolicitudOut,
    ResponderSolicitudIn,
    ResponderSolicitudOut,
)
from app.services.solicitud_agendamiento import (
    actualizarSolicitud,
    crearSolicitud,
    eliminarSolicitud,
    listarSolicitudes,
    obtenerSolicitudPorId,
    publicarSolicitud,
    responderSolicitud,
)
from app.services.permisos import (
    get_current_user_context,
    require_convivencia,
    requiere_propietario_o_personal,
)

router = APIRouter(
    prefix="/solicitudes-agendamiento",
    tags=["solicitudes-agendamiento"],
    dependencies=[Depends(get_current_user_context)],
)


@router.get("/", response_model=list[ObtenerSolicitudOut])
def listar(
    estado: Optional[EstadoSolicitud] = Query(None),
    solicitante_id: Optional[UUID] = Query(None),
    incluir_no_publicadas: bool = Query(
        False,
        description="Incluye borradores. Por defecto las solicitudes no publicadas quedan ocultas.",
    ),
    conn=Depends(get_conn),
    usuario=Depends(get_current_user_context),
):
    if usuario["categoria"] == "convivencia":
        solicitante_id_filtro = solicitante_id
    elif usuario["categoria"] in {"apoderado", "estudiante"}:
        solicitante_id_filtro = usuario["id"]
    else:
        raise HTTPException(status_code=403, detail="No tienes permisos para ver solicitudes")
    return listarSolicitudes(
        conn,
        estado=estado,
        solicitante_id=solicitante_id_filtro,
        incluir_no_publicadas=incluir_no_publicadas,
    )


@router.post("/crear", response_model=CrearSolicitudOut)
def crear(
    solicitud: CrearSolicitudIn,
    conn=Depends(get_conn),
    usuario=Depends(get_current_user_context),
):
    """Crea una solicitud y devuelve un comprobante con id, fecha y estado.

    Por defecto la solicitud queda en estado 'pendiente' y notifica a
    Convivencia. El chat puede enviar `estado='no_publicada'` para guardar un
    borrador preliminar que luego se confirma con `/publicar`.
    """
    if usuario["categoria"] not in {"apoderado", "estudiante"}:
        raise HTTPException(status_code=403, detail="No tienes permisos para crear solicitudes")
    datos = solicitud.model_dump()
    datos["solicitante_id"] = usuario["id"]
    nueva = crearSolicitud(datos, conn)
    if not nueva:
        raise HTTPException(
            status_code=400,
            detail="Error al crear la solicitud. Verifica que el solicitante exista.",
        )

    if nueva["estado"] == "no_publicada":
        mensaje = (
            "Borrador de solicitud creado. Confírmalo con "
            f"POST /solicitudes-agendamiento/{nueva['id']}/publicar "
            "para que Convivencia lo reciba."
        )
    else:
        mensaje = "Solicitud de agendamiento creada exitosamente"

    return {
        "mensaje": mensaje,
        "comprobante": {
            "id": nueva["id"],
            "fecha_creacion": nueva["fecha_creacion"],
            "estado": nueva["estado"],
        },
        "solicitud": nueva,
    }


@router.get("/{id}", response_model=ObtenerSolicitudOut)
def obtener(
    id: UUID,
    conn=Depends(get_conn),
    usuario=Depends(get_current_user_context),
):
    data = obtenerSolicitudPorId(id, conn)
    if not data:
        raise HTTPException(status_code=404, detail="Solicitud no encontrada")
    requiere_propietario_o_personal(
        usuario,
        data["solicitante_id"],
        personal=("convivencia",),
    )
    return data


@router.patch("/actualizar/{id}", response_model=ObtenerSolicitudOut)
def actualizar(
    id: UUID,
    solicitud: ActualizarSolicitudIn,
    conn=Depends(get_conn),
    usuario=Depends(get_current_user_context),
):
    actual = obtenerSolicitudPorId(id, conn)
    if not actual:
        raise HTTPException(status_code=404, detail="Solicitud no encontrada")
    requiere_propietario_o_personal(
        usuario,
        actual["solicitante_id"],
        personal=("convivencia",),
    )
    data, error = actualizarSolicitud(
        id,
        solicitud.model_dump(exclude_unset=True),
        conn,
    )
    if not data:
        raise HTTPException(status_code=400, detail=error)
    return data


@router.post("/{id}/publicar", response_model=ObtenerSolicitudOut)
def publicar(
    id: UUID,
    conn=Depends(get_conn),
    usuario=Depends(get_current_user_context),
):
    """Confirma una solicitud creada por el chat y la hace visible."""
    actual = obtenerSolicitudPorId(id, conn)
    if not actual:
        raise HTTPException(status_code=404, detail="Solicitud no encontrada")
    requiere_propietario_o_personal(
        usuario,
        actual["solicitante_id"],
        personal=("convivencia",),
    )
    data, error = publicarSolicitud(id, conn)
    if not data:
        raise HTTPException(status_code=400, detail=error)
    return data


@router.post(
    "/{id}/responder",
    response_model=ResponderSolicitudOut,
    dependencies=[Depends(require_convivencia)],
)
def responder(
    id: UUID,
    body: ResponderSolicitudIn,
    conn=Depends(get_conn),
    usuario=Depends(require_convivencia),
):
    """Aprueba, modifica o rechaza una solicitud pendiente.

    Al aprobar o modificar, la cita se crea automáticamente con el día, la
    hora y la duración enviados, en la misma transacción.
    """
    datos = body.model_dump()
    datos["encargado_id"] = usuario["id"]
    data, error = responderSolicitud(id, datos, conn)
    if not data:
        raise HTTPException(status_code=400, detail=error)
    return data


@router.delete("/eliminar/{id}", response_model=str)
def eliminar(
    id: UUID,
    conn=Depends(get_conn),
    usuario=Depends(get_current_user_context),
):
    actual = obtenerSolicitudPorId(id, conn)
    if not actual:
        raise HTTPException(status_code=404, detail="Solicitud no encontrada")
    requiere_propietario_o_personal(
        usuario,
        actual["solicitante_id"],
        personal=("convivencia",),
    )
    status = eliminarSolicitud(id, conn)
    if not status:
        raise HTTPException(status_code=400, detail="Error al eliminar la solicitud")
    return "Solicitud eliminada exitosamente"
