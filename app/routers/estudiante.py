from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException

from app.database import get_conn
from app.schemas.estudiante import ActualizarEstudianteIn, EstudianteDetalleOut
from app.services.estudiante import (
    actualizarEstudiante,
    listarEstudiantes,
    obtenerEstudiantePorId,
)
from app.services.permisos import get_current_user_context, require_admin

router = APIRouter(
    prefix="/estudiantes",
    tags=["estudiantes"],
    dependencies=[Depends(get_current_user_context)],
)


@router.get("", response_model=list[EstudianteDetalleOut])
def listar(conn=Depends(get_conn), _usuario=Depends(require_admin)):
    return listarEstudiantes(conn)


@router.get("/{estudiante_id}", response_model=EstudianteDetalleOut)
def obtener(
    estudiante_id: UUID,
    conn=Depends(get_conn),
    _usuario=Depends(require_admin),
):
    estudiante = obtenerEstudiantePorId(estudiante_id, conn)
    if not estudiante:
        raise HTTPException(status_code=404, detail="Estudiante no encontrado")
    return estudiante


@router.patch("/actualizar/{estudiante_id}", response_model=EstudianteDetalleOut)
def actualizar(
    estudiante_id: UUID,
    estudiante: ActualizarEstudianteIn,
    conn=Depends(get_conn),
    _usuario=Depends(require_admin),
):
    actualizado, error = actualizarEstudiante(
        estudiante_id,
        estudiante.model_dump(exclude_unset=True),
        conn,
    )
    if error == "Estudiante no encontrado":
        raise HTTPException(status_code=404, detail=error)
    if error:
        raise HTTPException(status_code=400, detail=error)
    return actualizado
