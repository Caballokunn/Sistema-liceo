from typing import Optional
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query
from app.database import get_conn
from app.schemas.caso import (
    ActualizarCasoIn,
    CambiarEstadoCasoIn,
    CrearCasoIn,
    DerivarCasoIn,
    EstadoCaso,
    ObtenerCasoOut,
    ParticipanteCasoIn,
)
from app.services.caso import (
    actualizarCaso,
    agregarParticipante,
    cambiarEstadoCaso,
    crearCaso,
    derivarCaso,
    listarCasos,
    obtenerCasoPorId,
    quitarParticipante,
)
from app.services.permisos import (
    get_current_user_context,
    require_convivencia,
)

router = APIRouter(
    prefix="/casos",
    tags=["casos"],
    dependencies=[Depends(get_current_user_context)],
)


def _caso_derivado_visible(caso: dict, usuario: dict) -> dict:
    if caso["departamento_id"] != usuario["departamento_id"]:
        raise HTTPException(status_code=404, detail="Caso no encontrado")
    return {
        **caso,
        "tipo_caso": "Caso derivado",
        "titulo": "Caso derivado",
        "descripcion": None,
        "encargado_id": None,
        "encargado_nombre": None,
        "participantes": [],
    }


@router.get("/", response_model=list[ObtenerCasoOut])
def listar(
    estado: Optional[EstadoCaso] = Query(None),
    departamento_id: Optional[int] = Query(None),
    encargado_id: Optional[UUID] = Query(None),
    conn=Depends(get_conn),
    usuario=Depends(get_current_user_context),
):
    if usuario["categoria"] == "convivencia":
        return listarCasos(
            conn,
            estado=estado,
            departamento_id=departamento_id,
            encargado_id=encargado_id,
        )
    if usuario["categoria"] == "derivado":
        casos = listarCasos(
            conn,
            estado=estado,
            departamento_id=usuario["departamento_id"],
        )
        return [_caso_derivado_visible(caso, usuario) for caso in casos]
    raise HTTPException(status_code=403, detail="No tienes permisos para ver casos")


@router.get("/{id}", response_model=ObtenerCasoOut)
def obtener(
    id: int,
    conn=Depends(get_conn),
    usuario=Depends(get_current_user_context),
):
    data = obtenerCasoPorId(id, conn)
    if not data:
        raise HTTPException(status_code=404, detail="Caso no encontrado")
    if usuario["categoria"] == "derivado":
        return _caso_derivado_visible(data, usuario)
    if usuario["categoria"] != "convivencia":
        raise HTTPException(status_code=403, detail="No tienes permisos para ver casos")
    return data


@router.post("/crear", response_model=ObtenerCasoOut, dependencies=[Depends(require_convivencia)])
def crear(caso: CrearCasoIn, conn=Depends(get_conn)):
    nuevo = crearCaso(caso.model_dump(), conn)
    if not nuevo:
        raise HTTPException(
            status_code=400,
            detail="Error al crear el caso. Verifica que departamento_id y los usuarios existan.",
        )
    return nuevo


@router.patch(
    "/actualizar/{id}",
    response_model=ObtenerCasoOut,
    dependencies=[Depends(require_convivencia)],
)
def actualizar(id: int, caso: ActualizarCasoIn, conn=Depends(get_conn)):
    data = actualizarCaso(id, caso.model_dump(exclude_unset=True), conn)
    if not data:
        raise HTTPException(status_code=400, detail="Error al actualizar el caso o sin cambios")
    return data


@router.patch("/{id}/estado", response_model=str)
def cambiar_estado(
    id: int,
    body: CambiarEstadoCasoIn,
    conn=Depends(get_conn),
    usuario=Depends(get_current_user_context),
):
    if usuario["categoria"] == "derivado":
        caso = obtenerCasoPorId(id, conn)
        if not caso or caso["departamento_id"] != usuario["departamento_id"]:
            raise HTTPException(status_code=404, detail="Caso no encontrado")
    elif usuario["categoria"] != "convivencia":
        raise HTTPException(status_code=403, detail="No tienes permisos para cambiar casos")
    status = cambiarEstadoCaso(id, body.estado, conn)
    if not status:
        raise HTTPException(status_code=404, detail="Caso no encontrado")
    return f"Estado actualizado a '{body.estado}'"


@router.post(
    "/{id}/derivar",
    response_model=str,
    dependencies=[Depends(require_convivencia)],
)
def derivar(id: int, body: DerivarCasoIn, conn=Depends(get_conn)):
    ok, mensaje = derivarCaso(
        caso_id=id,
        departamento_destino_id=body.departamento_destino_id,
        encargado_destino_id=body.encargado_destino_id,
        instrucciones=body.instrucciones,
        conn=conn,
    )
    if not ok:
        raise HTTPException(status_code=400, detail=mensaje)
    return mensaje


@router.post(
    "/{id}/participantes",
    response_model=str,
    dependencies=[Depends(require_convivencia)],
)
def vincular_participante(id: int, participante: ParticipanteCasoIn, conn=Depends(get_conn)):
    ok = agregarParticipante(id, participante.usuario_id, participante.rol_en_caso, conn)
    if not ok:
        raise HTTPException(status_code=400, detail="Error al agregar participante al caso")
    return "Participante vinculado exitosamente"


@router.delete(
    "/{id}/participantes/{usuario_id}",
    response_model=str,
    dependencies=[Depends(require_convivencia)],
)
def desvincular_participante(id: int, usuario_id: UUID, conn=Depends(get_conn)):
    ok = quitarParticipante(id, usuario_id, conn)
    if not ok:
        raise HTTPException(
            status_code=404,
            detail="Participante no encontrado en el caso",
        )
    return "Participante desvinculado exitosamente"
