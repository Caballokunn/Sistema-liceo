from datetime import date
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query

from app.database import get_conn
from app.schemas.agenda import AgendaOut
from app.schemas.cita import EstadoCita
from app.services.agenda import obtenerAgenda

router = APIRouter(prefix="/agenda", tags=["agenda"])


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
):
    """Agenda del encargado agrupada por día."""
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
