from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query

from app.database import get_conn
from app.schemas.publicacion import (
    ActualizarPublicacionIn,
    CrearPublicacionIn,
    ObtenerPublicacionOut,
)
from app.services.publicacion import (
    actualizarPublicacion,
    crearPublicacion,
    eliminarPublicacion,
    listarPublicaciones,
    obtenerPublicacionPorId,
    publicarPublicacion,
)


router = APIRouter(prefix="/publicaciones", tags=["publicaciones"])


@router.get("/", response_model=list[ObtenerPublicacionOut])
def listar(
    publicado: bool | None = Query(None),
    autor_id: UUID | None = Query(None),
    categoria: str | None = Query(None),
    rol_audiencia_id: int | None = Query(None),
    conn=Depends(get_conn),
):
    return listarPublicaciones(
        conn,
        publicado=publicado,
        autor_id=autor_id,
        categoria=categoria,
        rol_audiencia_id=rol_audiencia_id,
    )


@router.get("/{id}", response_model=ObtenerPublicacionOut)
def obtener(id: UUID, conn=Depends(get_conn)):
    data = obtenerPublicacionPorId(id, conn)
    if not data:
        raise HTTPException(status_code=404, detail="Publicacion no encontrada")
    return data


@router.post("/crear", response_model=ObtenerPublicacionOut)
def crear(body: CrearPublicacionIn, conn=Depends(get_conn)):
    data = crearPublicacion(body.model_dump(), conn)
    if not data:
        raise HTTPException(
            status_code=400,
            detail="Error al crear la publicacion o alguna audiencia no existe",
        )
    return data


@router.patch("/actualizar/{id}", response_model=ObtenerPublicacionOut)
def actualizar(id: UUID, body: ActualizarPublicacionIn, conn=Depends(get_conn)):
    data = actualizarPublicacion(id, body.model_dump(exclude_none=True), conn)
    if not data:
        raise HTTPException(status_code=400, detail="Publicacion no encontrada o sin cambios")
    return data


@router.patch("/{id}/publicar", response_model=ObtenerPublicacionOut)
def publicar(id: UUID, publicado: bool = Query(True), conn=Depends(get_conn)):
    data = publicarPublicacion(id, publicado, conn)
    if not data:
        raise HTTPException(status_code=404, detail="Publicacion no encontrada")
    return data


@router.delete("/eliminar/{id}", response_model=str)
def eliminar(id: UUID, conn=Depends(get_conn)):
    if not eliminarPublicacion(id, conn):
        raise HTTPException(status_code=404, detail="Publicacion no encontrada")
    return "Publicacion eliminada exitosamente"
