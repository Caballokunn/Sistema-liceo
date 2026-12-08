import re
import unicodedata
from collections.abc import Callable
from typing import Any
from uuid import UUID

from fastapi import Depends, HTTPException, status

from app.config import DEPARTAMENTO_CONVIVENCIA
from app.database import get_conn
from app.services.auth import get_current_user


_ROLES_ADMIN = {"admin", "administrador", "administrador ti"}
_ROLES_CONVIVENCIA = {
    "convivencia",
    "convivencia escolar",
    "equipo convivencia",
    "equipo convivencia escolar",
    "equipo de convivencia",
    "equipo de convivencia escolar",
    "encargado convivencia",
    "encargado a de convivencia escolar",
    "encargado de convivencia",
    "encargado convivencia escolar",
    "encargado de convivencia escolar",
    "trabajador social",
    "trabajador social encargado de convivencia escolar",
}
_ROLES_DERIVADOS = {
    "personal derivado",
    "utp",
    "inspector",
    "inspectoria",
    "inspectoria general",
    "inspector general",
    "orientador",
    "orientador a",
    "orientacion",
    "pie",
}
_DEPARTAMENTOS_DERIVADOS = {"utp", "inspectoria", "orientacion", "pie"}


def _normalizar(valor: str | None) -> str:
    texto = unicodedata.normalize("NFKD", valor or "")
    texto = "".join(
        caracter for caracter in texto if not unicodedata.combining(caracter)
    )
    return re.sub(r"[^a-z0-9]+", " ", texto.casefold()).strip()


def _es_departamento_derivado(departamento: str) -> bool:
    return (
        departamento in _DEPARTAMENTOS_DERIVADOS
        or departamento.startswith("unidad tecnico pedagogica")
        or departamento.startswith("inspectoria ")
        or departamento.startswith("orientacion ")
        or departamento.startswith("programa de integracion escolar")
    )


def clasificarUsuario(usuario: dict[str, Any]) -> str:
    rol = _normalizar(usuario.get("rol"))
    departamento = _normalizar(usuario.get("departamento"))

    if rol in _ROLES_ADMIN:
        return "administrador"
    if rol in {"apoderado", "apoderada", "apoderado a"}:
        return "apoderado"
    if rol in {"estudiante", "alumno", "alumna"}:
        return "estudiante"
    if rol in {
        "profesor",
        "profesora",
        "docente",
        "profesor docente",
        "profesor de aula",
        "profesor jefe",
        "profesora jefe",
        "profesor a jefe",
        "profesora a jefe",
    }:
        return "docente"
    es_rol_derivado = rol in _ROLES_DERIVADOS or rol.startswith("personal derivado ")
    if es_rol_derivado:
        return "derivado" if _es_departamento_derivado(departamento) else "desconocido"
    if _es_departamento_derivado(departamento):
        return "derivado"
    if (
        rol in _ROLES_CONVIVENCIA
        or departamento == _normalizar(DEPARTAMENTO_CONVIVENCIA)
    ):
        return "convivencia"
    return "desconocido"


def obtenerCategoriaDeUsuario(cur, usuario_id: UUID) -> str | None:
    """Categoría vigente de un usuario, usando un cursor ya abierto."""
    cur.execute(
        """
        SELECT u.id, r.nombre AS rol, d.nombre AS departamento
        FROM usuarios u
        JOIN roles r ON r.id = u.rol_id
        LEFT JOIN departamentos d ON d.id = u.departamento_id
        WHERE u.id = %s
        """,
        (usuario_id,),
    )
    fila = cur.fetchone()
    return clasificarUsuario(fila) if fila else None


def get_current_user_context(
    usuario: dict = Depends(get_current_user),
    conn=Depends(get_conn),
) -> dict[str, Any]:
    try:
        usuario_id = UUID(usuario["id"])
    except (KeyError, TypeError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token inválido o expirado",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    fila = conn.execute(
        """
        SELECT u.id, u.rol_id, r.nombre AS rol,
               u.departamento_id, d.nombre AS departamento
        FROM usuarios u
        JOIN roles r ON r.id = u.rol_id
        LEFT JOIN departamentos d ON d.id = u.departamento_id
        WHERE u.id = %s
        """,
        (usuario_id,),
    ).fetchone()
    if not fila:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="El usuario del token ya no existe",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return {**fila, "categoria": clasificarUsuario(fila)}


def require_categories(*categorias: str) -> Callable:
    permitidas = frozenset(categorias)

    def verificar(usuario: dict = Depends(get_current_user_context)) -> dict:
        if usuario["categoria"] not in permitidas:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="No tienes permisos para realizar esta operación",
            )
        return usuario

    return verificar


def requiere_propietario_o_personal(
    usuario: dict,
    propietario_id: UUID | str | None,
    personal: tuple[str, ...] = ("administrador", "convivencia"),
) -> None:
    if usuario["categoria"] in personal:
        return
    if propietario_id is not None and UUID(str(propietario_id)) == usuario["id"]:
        return
    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail="Registro no encontrado",
    )


require_admin = require_categories("administrador")
require_convivencia = require_categories("convivencia")
require_admin_or_convivencia = require_categories("administrador", "convivencia")
