from fastapi import APIRouter, Depends, HTTPException
from app.database import get_conn
from app.schemas.rol import ObtenerRolOut, CrearRolIn
from app.services.rol import obtenerRoles, obtenerRolPorId, crearRol, actualizarRol, eliminarRol
from app.services.permisos import get_current_user_context, require_admin

router = APIRouter(
    prefix="/roles",
    tags=["roles"],
    dependencies=[Depends(get_current_user_context)],
)

@router.get("", response_model=list[ObtenerRolOut])
def listar(conn=Depends(get_conn), _usuario=Depends(require_admin)):
    data = obtenerRoles(conn)
    if data is None:
        raise HTTPException(status_code=500, detail="Error al obtener los roles")
    return data

@router.get("/{id}", response_model=ObtenerRolOut)
def obtener(id: int, conn=Depends(get_conn), _usuario=Depends(require_admin)):
    data = obtenerRolPorId(id, conn)
    if not data:
        raise HTTPException(status_code=404, detail="Rol no encontrado")
    return data

@router.post("/crear", response_model=str)
def crear(rol: CrearRolIn, conn=Depends(get_conn), _usuario=Depends(require_admin)):
    status = crearRol(rol.dict(), conn)
    if not status:
        raise HTTPException(status_code=400, detail="Error al crear el rol")
    return 'Rol creado exitosamente'

@router.patch("/actualizar/{id}", response_model=str)
def actualizar(
    id: int,
    rol: CrearRolIn,
    conn=Depends(get_conn),
    _usuario=Depends(require_admin),
):
    status = actualizarRol(id, rol.dict(), conn)
    if not status:
        raise HTTPException(status_code=400, detail="Error al actualizar el rol")
    return 'Rol actualizado exitosamente'

@router.delete("/eliminar/{id}", response_model=str)
def eliminar(id: int, conn=Depends(get_conn), _usuario=Depends(require_admin)):
    status = eliminarRol(id, conn)
    if not status:
        raise HTTPException(status_code=400, detail="Error al eliminar el rol")
    return 'Rol eliminado exitosamente'
