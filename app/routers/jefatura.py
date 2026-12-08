from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException

from app.database import get_conn
from app.schemas.jefatura import EstudianteJefaturaOut, TrazabilidadCasoOut
from app.services.jefatura import (
    esEstudianteDeJefatura,
    listarEstudiantesJefatura,
    obtenerTrazabilidadEstudiante,
)
from app.services.permisos import get_current_user_context

router = APIRouter(
    prefix="/jefatura",
    tags=["jefatura"],
    dependencies=[Depends(get_current_user_context)],
)


def _validar_docente(usuario: dict) -> None:
    if usuario["categoria"] != "docente":
        raise HTTPException(
            status_code=403,
            detail="Solo los docentes pueden consultar la jefatura",
        )


@router.get("/estudiantes", response_model=list[EstudianteJefaturaOut])
def listar_estudiantes(
    conn=Depends(get_conn),
    usuario=Depends(get_current_user_context),
):
    _validar_docente(usuario)
    return listarEstudiantesJefatura(usuario["id"], conn)


@router.get(
    "/estudiantes/{estudiante_id}/casos",
    response_model=list[TrazabilidadCasoOut],
)
def listar_casos_estudiante(
    estudiante_id: UUID,
    conn=Depends(get_conn),
    usuario=Depends(get_current_user_context),
):
    _validar_docente(usuario)

    # 404 tanto si el estudiante no existe como si pertenece a otro curso:
    # así no se revela la existencia de estudiantes ajenos a la jefatura.
    if not esEstudianteDeJefatura(estudiante_id, usuario["id"], conn):
        raise HTTPException(
            status_code=404,
            detail="Estudiante no encontrado en su jefatura",
        )

    return obtenerTrazabilidadEstudiante(estudiante_id, conn)
