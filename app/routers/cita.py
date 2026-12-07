from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query

from app.database import get_conn
from app.schemas.cita import (
    ActualizarCitaIn,
    ConfirmarAsistenciaIn,
    CrearCitaIn,
    EstadoCita,
    ObtenerCitaOut,
    ReagendarCitaIn,
)
from app.schemas.solicitud_agendamiento import ReagendarCitaOut
from app.services.cita import (
    actualizarCita,
    confirmarAsistencia,
    crearCita,
    eliminarCita,
    listarCitas,
    obtenerCitaPorId,
    reagendarCita,
)
from app.services.permisos import (
    get_current_user_context,
    require_convivencia,
    requiere_propietario_o_personal,
)

router = APIRouter(
    prefix="/citas",
    tags=["citas"],
    dependencies=[Depends(get_current_user_context)],
)


@router.get("/", response_model=list[ObtenerCitaOut])
def listar(
    estado: Optional[EstadoCita] = Query(None),
    solicitud_id: Optional[UUID] = Query(None),
    solicitante_id: Optional[UUID] = Query(None),
    incluir_no_publicadas: bool = Query(
        False,
        description="Incluye citas de solicitudes aún no publicadas.",
    ),
    conn=Depends(get_conn),
    usuario=Depends(get_current_user_context),
):
    if usuario["categoria"] == "convivencia":
        solicitante_id_filtro = solicitante_id
    elif usuario["categoria"] in {"apoderado", "estudiante"}:
        solicitante_id_filtro = usuario["id"]
    else:
        raise HTTPException(status_code=403, detail="No tienes permisos para ver citas")
    return listarCitas(
        conn,
        estado=estado,
        solicitud_id=solicitud_id,
        solicitante_id=solicitante_id_filtro,
        incluir_no_publicadas=incluir_no_publicadas,
    )


@router.post(
    "/crear",
    response_model=ObtenerCitaOut,
    dependencies=[Depends(require_convivencia)],
)
def crear(cita: CrearCitaIn, conn=Depends(get_conn)):
    nueva, error = crearCita(cita.model_dump(), conn)
    if not nueva:
        raise HTTPException(
            status_code=400,
            detail=error or "Error al crear la cita",
        )
    return nueva


@router.get("/{id}", response_model=ObtenerCitaOut)
def obtener(
    id: int,
    conn=Depends(get_conn),
    usuario=Depends(get_current_user_context),
):
    data = obtenerCitaPorId(id, conn)
    if not data:
        raise HTTPException(status_code=404, detail="Cita no encontrada")
    requiere_propietario_o_personal(
        usuario,
        data["solicitante_id"],
        personal=("convivencia",),
    )
    return data


@router.patch("/{id}/mi-asistencia", response_model=ObtenerCitaOut)
def confirmar_mi_asistencia(
    id: int,
    body: ConfirmarAsistenciaIn,
    conn=Depends(get_conn),
    usuario=Depends(get_current_user_context),
):
    """Confirma o retira la asistencia del usuario autenticado.

    Reutiliza `cita_participantes.asiste`. El usuario debe ser participante
    de la cita o su solicitante, y la cita debe estar `programada`.
    """
    data, error = confirmarAsistencia(id, usuario["id"], body.asiste, conn)
    if not data:
        status_code = (
            404
            if error in {"Cita no encontrada", "No eres participante de esta cita"}
            else 400
        )
        raise HTTPException(status_code=status_code, detail=error)
    return data


@router.patch(
    "/actualizar/{id}",
    response_model=ObtenerCitaOut,
    dependencies=[Depends(require_convivencia)],
)
def actualizar(id: int, cita: ActualizarCitaIn, conn=Depends(get_conn)):
    data, error = actualizarCita(id, cita.model_dump(exclude_unset=True), conn)
    if not data:
        raise HTTPException(
            status_code=400,
            detail=error or "Error al actualizar la cita",
        )
    return data


@router.post("/{id}/reagendar", response_model=ReagendarCitaOut)
def reagendar(
    id: int,
    body: ReagendarCitaIn,
    conn=Depends(get_conn),
    usuario=Depends(get_current_user_context),
):
    """Marca la cita como reagendada y genera una nueva solicitud.

    La nueva solicitud queda enlazada a la solicitud original mediante
    `solicitud_inicial`.
    """
    cita = obtenerCitaPorId(id, conn)
    if not cita:
        raise HTTPException(status_code=404, detail="Cita no encontrada")
    requiere_propietario_o_personal(
        usuario,
        cita["solicitante_id"],
        personal=("convivencia",),
    )
    data, mensaje = reagendarCita(id, body.model_dump(), conn)
    if not data:
        raise HTTPException(status_code=400, detail=mensaje)
    return {"mensaje": mensaje, **data}


@router.post("/{id}/cancelar", response_model=ObtenerCitaOut)
def cancelar(
    id: int,
    conn=Depends(get_conn),
    usuario=Depends(get_current_user_context),
):
    cita = obtenerCitaPorId(id, conn)
    if not cita:
        raise HTTPException(status_code=404, detail="Cita no encontrada")
    requiere_propietario_o_personal(
        usuario,
        cita["solicitante_id"],
        personal=("convivencia",),
    )
    if cita["estado"] != "programada":
        raise HTTPException(
            status_code=400,
            detail="Solo se pueden cancelar citas programadas",
        )
    actualizada, error = actualizarCita(id, {"estado": "cancelada"}, conn)
    if not actualizada:
        raise HTTPException(status_code=400, detail=error)
    return actualizada


@router.delete(
    "/eliminar/{id}",
    response_model=str,
    dependencies=[Depends(require_convivencia)],
)
def eliminar(id: int, conn=Depends(get_conn)):
    status = eliminarCita(id, conn)
    if not status:
        raise HTTPException(status_code=400, detail="Error al eliminar la cita")
    return "Cita eliminada exitosamente"
