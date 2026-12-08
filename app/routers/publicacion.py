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
from app.services.permisos import (
    get_current_user_context,
    require_admin_or_convivencia,
)


CATEGORIAS_GESTION = {"administrador", "convivencia"}

router = APIRouter(
    prefix="/publicaciones",
    tags=["publicaciones"],
    dependencies=[Depends(get_current_user_context)],
)


@router.get("/", response_model=list[ObtenerPublicacionOut])
def listar(
    publicado: bool | None = Query(None),
    autor_id: UUID | None = Query(None),
    categoria: str | None = Query(None),
    rol_audiencia_id: int | None = Query(None),
    conn=Depends(get_conn),
    usuario=Depends(get_current_user_context),
):
    if usuario["categoria"] in CATEGORIAS_GESTION:
        publicado_filtro = publicado
        rol_audiencia_filtro = rol_audiencia_id
    else:
        publicado_filtro = True
        rol_audiencia_filtro = usuario["rol_id"]
    return listarPublicaciones(
        conn,
        publicado=publicado_filtro,
        autor_id=autor_id if usuario["categoria"] in CATEGORIAS_GESTION else None,
        categoria=categoria,
        rol_audiencia_id=rol_audiencia_filtro,
    )


@router.get("/{id}", response_model=ObtenerPublicacionOut)
def obtener(
    id: UUID,
    conn=Depends(get_conn),
    usuario=Depends(get_current_user_context),
):
    data = obtenerPublicacionPorId(id, conn)
    if not data:
        raise HTTPException(status_code=404, detail="Publicacion no encontrada")
    audiencias = data.get("audiencias", [])
    visible_por_rol = not audiencias or any(
        audiencia["id"] == usuario["rol_id"] for audiencia in audiencias
    )
    if usuario["categoria"] not in CATEGORIAS_GESTION and (
        not data["publicado"] or not visible_por_rol
    ):
        raise HTTPException(status_code=404, detail="Publicacion no encontrada")
    return data


@router.post(
    "/crear",
    response_model=ObtenerPublicacionOut,
    dependencies=[Depends(require_admin_or_convivencia)],
)
def crear(
    body: CrearPublicacionIn,
    conn=Depends(get_conn),
    usuario=Depends(get_current_user_context),
):
    datos = body.model_dump()
    datos["autor_id"] = usuario["id"]
    data = crearPublicacion(datos, conn)
    if not data:
        raise HTTPException(
            status_code=400,
            detail="Error al crear la publicacion o alguna audiencia no existe",
        )
    return data


@router.patch(
    "/actualizar/{id}",
    response_model=ObtenerPublicacionOut,
    dependencies=[Depends(require_admin_or_convivencia)],
)
def actualizar(id: UUID, body: ActualizarPublicacionIn, conn=Depends(get_conn)):
    data = actualizarPublicacion(id, body.model_dump(exclude_none=True), conn)
    if not data:
        raise HTTPException(status_code=400, detail="Publicacion no encontrada o sin cambios")
    return data


@router.patch(
    "/{id}/publicar",
    response_model=ObtenerPublicacionOut,
    dependencies=[Depends(require_admin_or_convivencia)],
)
def publicar(id: UUID, publicado: bool = Query(True), conn=Depends(get_conn)):
    data = publicarPublicacion(id, publicado, conn)
    if not data:
        raise HTTPException(status_code=404, detail="Publicacion no encontrada")
    return data


@router.delete(
    "/eliminar/{id}",
    response_model=str,
    dependencies=[Depends(require_admin_or_convivencia)],
)
def eliminar(id: UUID, conn=Depends(get_conn)):
    if not eliminarPublicacion(id, conn):
        raise HTTPException(status_code=404, detail="Publicacion no encontrada")
    return "Publicacion eliminada exitosamente"
