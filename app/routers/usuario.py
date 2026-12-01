from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query

from app.database import get_conn
from app.schemas.usuario import (
    ListarUsuarioOut,
    ObtenerUsuarioOut,
    CrearUsuarioIn,
    ActualizarUsuarioIn,
)
from app.services.usuario import (
    actualizarUsuario,
    crearUsuario,
    eliminarUsuario,
    listarUsuarios,
    obtenerUsuarioPorId,
)

router = APIRouter(prefix="/usuarios", tags=["usuarios"])


@router.get("/", response_model=list[ListarUsuarioOut])
def listar(
    rol_id: Optional[int] = Query(None),
    departamento_id: Optional[int] = Query(None),
    conn=Depends(get_conn),
):
    return listarUsuarios(
        conn,
        rol_id=rol_id,
        departamento_id=departamento_id,
    )


@router.get("/{id}", response_model=ObtenerUsuarioOut)
def obtener(id: UUID, conn=Depends(get_conn)):
    data = obtenerUsuarioPorId(id, conn)
    if not data:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")
    return data

@router.post("/crear", response_model=ObtenerUsuarioOut)
def crear(usuario: CrearUsuarioIn, conn=Depends(get_conn)):
    nuevo = crearUsuario(usuario.model_dump(), conn)
    if not nuevo:
        raise HTTPException(status_code=400, detail="Error al crear el usuario")
    return nuevo

@router.patch("/actualizar/{id}", response_model=ObtenerUsuarioOut)
def actualizar(id: UUID, usuario: ActualizarUsuarioIn, conn=Depends(get_conn)):
    actualizado = actualizarUsuario(id, usuario.model_dump(), conn)
    if not actualizado:
        raise HTTPException(
            status_code=400,
            detail="Error al actualizar el usuario o usuario no encontrado",
        )
    return actualizado

@router.delete("/eliminar/{id}", response_model=str)
def eliminar(id: UUID, conn=Depends(get_conn)):
    status = eliminarUsuario(id, conn)
    if not status:
        raise HTTPException(status_code=400, detail="Error al eliminar el usuario")
    return 'Usuario eliminado exitosamente'