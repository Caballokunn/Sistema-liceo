from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException

from app.database import get_conn
from app.schemas.curso import (
    ActualizarCursoIn,
    AgregarEstudianteCursoIn,
    CrearCursoIn,
    ObtenerCursoOut,
)
from app.schemas.estudiante import EstudianteDetalleOut
from app.services.curso import (
    actualizarCurso,
    agregarEstudianteCurso,
    crearCurso,
    listarCursos,
    obtenerCursoPorId,
    quitarEstudianteCurso,
)
from app.services.estudiante import listarEstudiantes
from app.services.permisos import get_current_user_context, require_admin

router = APIRouter(
    prefix="/cursos",
    tags=["cursos"],
    dependencies=[Depends(get_current_user_context)],
)


@router.get("", response_model=list[ObtenerCursoOut])
def listar(conn=Depends(get_conn), _usuario=Depends(require_admin)):
    return listarCursos(conn)


@router.get("/{id}", response_model=ObtenerCursoOut)
def obtener(id: int, conn=Depends(get_conn), _usuario=Depends(require_admin)):
    curso = obtenerCursoPorId(id, conn)
    if not curso:
        raise HTTPException(status_code=404, detail="Curso no encontrado")
    return curso


@router.post("/crear", response_model=ObtenerCursoOut)
def crear(
    curso: CrearCursoIn,
    conn=Depends(get_conn),
    _usuario=Depends(require_admin),
):
    nuevo, error = crearCurso(curso.model_dump(), conn)
    if error:
        raise HTTPException(status_code=400, detail=error)
    return nuevo


@router.patch("/actualizar/{id}", response_model=ObtenerCursoOut)
def actualizar(
    id: int,
    curso: ActualizarCursoIn,
    conn=Depends(get_conn),
    _usuario=Depends(require_admin),
):
    actualizado, error = actualizarCurso(
        id,
        curso.model_dump(exclude_unset=True),
        conn,
    )
    if error == "Curso no encontrado":
        raise HTTPException(status_code=404, detail=error)
    if error:
        raise HTTPException(status_code=400, detail=error)
    return actualizado


@router.get(
    "/{curso_id}/estudiantes",
    response_model=list[EstudianteDetalleOut],
)
def listar_estudiantes_curso(
    curso_id: int,
    conn=Depends(get_conn),
    _usuario=Depends(require_admin),
):
    curso = obtenerCursoPorId(curso_id, conn)
    if not curso:
        raise HTTPException(status_code=404, detail="Curso no encontrado")
    return listarEstudiantes(conn, curso_id=curso_id)


@router.post(
    "/{curso_id}/estudiantes",
    response_model=EstudianteDetalleOut,
)
def agregar_estudiante_curso(
    curso_id: int,
    estudiante: AgregarEstudianteCursoIn,
    conn=Depends(get_conn),
    _usuario=Depends(require_admin),
):
    creado, error = agregarEstudianteCurso(
        curso_id,
        estudiante.model_dump(exclude_unset=True),
        conn,
    )
    if error == "Curso no encontrado":
        raise HTTPException(status_code=404, detail=error)
    if error:
        raise HTTPException(status_code=400, detail=error)
    return creado


@router.delete(
    "/{curso_id}/estudiantes/{estudiante_id}",
    response_model=str,
)
def quitar_estudiante_curso(
    curso_id: int,
    estudiante_id: UUID,
    conn=Depends(get_conn),
    _usuario=Depends(require_admin),
):
    ok, error = quitarEstudianteCurso(curso_id, estudiante_id, conn)
    if not ok:
        status_code = 404 if error == "Estudiante no encontrado en el curso" else 400
        raise HTTPException(status_code=status_code, detail=error)
    return "Estudiante quitado del curso exitosamente"
