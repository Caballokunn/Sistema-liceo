from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query

from app.database import get_conn
from app.schemas.cita import (
    ActualizarCitaIn,
    CrearCitaIn,
    EstadoCita,
    ObtenerCitaOut,
    ReagendarCitaIn,
)
from app.schemas.solicitud_agendamiento import ReagendarCitaOut
from app.services.cita import (
    actualizarCita,
    crearCita,
    eliminarCita,
    listarCitas,
    obtenerCitaPorId,
    reagendarCita,
)

router = APIRouter(prefix="/citas", tags=["citas"])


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
):
    return listarCitas(
        conn,
        estado=estado,
        solicitud_id=solicitud_id,
        solicitante_id=solicitante_id,
        incluir_no_publicadas=incluir_no_publicadas,
    )


@router.post("/crear", response_model=ObtenerCitaOut)
def crear(cita: CrearCitaIn, conn=Depends(get_conn)):
    nueva, error = crearCita(cita.model_dump(), conn)
    if not nueva:
        raise HTTPException(
            status_code=400,
            detail=error or "Error al crear la cita",
        )
    return nueva


@router.get("/{id}", response_model=ObtenerCitaOut)
def obtener(id: int, conn=Depends(get_conn)):
    data = obtenerCitaPorId(id, conn)
    if not data:
        raise HTTPException(status_code=404, detail="Cita no encontrada")
    return data


@router.patch("/actualizar/{id}", response_model=ObtenerCitaOut)
def actualizar(id: int, cita: ActualizarCitaIn, conn=Depends(get_conn)):
    data, error = actualizarCita(id, cita.model_dump(exclude_unset=True), conn)
    if not data:
        raise HTTPException(
            status_code=400,
            detail=error or "Error al actualizar la cita",
        )
    return data


@router.post("/{id}/reagendar", response_model=ReagendarCitaOut)
def reagendar(id: int, body: ReagendarCitaIn, conn=Depends(get_conn)):
    """Marca la cita como reagendada y genera una nueva solicitud.

    La nueva solicitud queda enlazada a la solicitud original mediante
    `solicitud_inicial`.
    """
    data, mensaje = reagendarCita(id, body.model_dump(), conn)
    if not data:
        raise HTTPException(status_code=400, detail=mensaje)
    return {"mensaje": mensaje, **data}


@router.delete("/eliminar/{id}", response_model=str)
def eliminar(id: int, conn=Depends(get_conn)):
    status = eliminarCita(id, conn)
    if not status:
        raise HTTPException(status_code=400, detail="Error al eliminar la cita")
    return "Cita eliminada exitosamente"
