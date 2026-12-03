from datetime import date
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query

from app.database import get_conn
from app.schemas.agenda import AgendaOut
from app.schemas.cita import EstadoCita
from app.services.agenda import obtenerAgenda
from app.services.permisos import get_current_user_context, require_convivencia

router = APIRouter(
    prefix="/agenda",
    tags=["agenda"],
    dependencies=[Depends(get_current_user_context)],
)


@router.get("/", response_model=AgendaOut)
def obtener(
    encargado_id: UUID = Query(
        ...,
        description="Usuario del encargado, perteneciente a Convivencia Escolar.",
    ),
    desde: Optional[date] = Query(None),
    hasta: Optional[date] = Query(None),
    estado: Optional[EstadoCita] = Query(None),
    conn=Depends(get_conn),
    usuario=Depends(require_convivencia),
):
    """Agenda del encargado agrupada por día."""
    if encargado_id != usuario["id"]:
        raise HTTPException(status_code=404, detail="Agenda no encontrada")
    if desde and hasta and desde > hasta:
        raise HTTPException(
            status_code=400,
            detail="'desde' no puede ser posterior a 'hasta'",
        )

    data = obtenerAgenda(
        encargado_id,
        conn,
        desde=desde,
        hasta=hasta,
        estado=estado,
    )
    if not data:
        raise HTTPException(
            status_code=404,
            detail="Encargado de Convivencia Escolar no encontrado",
        )
    return data
