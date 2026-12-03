from fastapi import APIRouter, Depends, HTTPException
from app.database import get_conn
from app.schemas.departamento import CrearDepartamentoIn, DepartamentoOut
from app.services.departamento import (
    crearDepartamento,
    inicializarDepartamentosBase,
    listarDepartamentos,
)
from app.services.permisos import get_current_user_context, require_admin

router = APIRouter(
    prefix="/departamento",
    tags=["departamentos"],
    dependencies=[Depends(get_current_user_context)],
)


@router.get("/", response_model=list[DepartamentoOut])
def listar(conn=Depends(get_conn), _usuario=Depends(require_admin)):
    return listarDepartamentos(conn)


@router.post("/crear", response_model=DepartamentoOut)
def crear(
    body: CrearDepartamentoIn,
    conn=Depends(get_conn),
    _usuario=Depends(require_admin),
):
    nuevo = crearDepartamento(body.nombre, conn)
    if not nuevo:
        raise HTTPException(
            status_code=400,
            detail="No se pudo crear el departamento (puede que ya exista ese nombre).",
        )
    return nuevo


@router.post("/seed", response_model=list[DepartamentoOut])
def poblar_base(conn=Depends(get_conn), _usuario=Depends(require_admin)):
    """Inserta los 5 departamentos institucionales definidos en el ERS."""
    return inicializarDepartamentosBase(conn)