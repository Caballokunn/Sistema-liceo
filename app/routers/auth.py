import logging

from fastapi import APIRouter, Depends, HTTPException, status

import app.config as config
from app.database import get_conn
from app.schemas.usuario import (
    AccesoDelegadoOut,
    LoginIn,
    SolicitarAccesoDelegadoIn,
    TokenOut,
)
from app.services.auth import (
    autenticar,
    crear_access_token,
    crear_token_delegado,
    obtenerApoderadoDeEstudiante,
)
from app.services.permisos import get_current_user_context


log = logging.getLogger("auth")

router = APIRouter(prefix="/auth", tags=["autenticacion"])


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, conn=Depends(get_conn)):
    usuario = autenticar(body.correo, body.contrasena, conn)
    if not usuario:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Correo o contraseña incorrectos",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return TokenOut(
        id_user=usuario["id"],
        access_token=crear_access_token(str(usuario["id"]), usuario["rol"]),
    )


@router.post("/delegado/solicitar", response_model=AccesoDelegadoOut)
def solicitar_acceso_delegado(
    body: SolicitarAccesoDelegadoIn,
    conn=Depends(get_conn),
    usuario=Depends(get_current_user_context),
):
    """Genera un token temporal para el apoderado desde el portal del estudiante.

    Se invoca con la sesión del estudiante y el correo del apoderado. El correo
    se valida contra el registro oficial (`estudiante_detalles.apoderado_id`).
    El token tiene como `sub` al apoderado, por lo que sirve para el resto de
    endpoints como una sesión normal suya.

    En modo demostración (`EXPOSE_DELEGATED_TOKEN=true`) el token se devuelve
    en la respuesta. En producción debe enviarse únicamente por correo.
    """
    apoderado = obtenerApoderadoDeEstudiante(usuario["id"], conn)
    if not apoderado:
        raise HTTPException(
            status_code=403,
            detail="El estudiante no tiene un apoderado registrado",
        )

    registrado = (apoderado["apoderado_correo"] or "").strip().casefold()
    ingresado = body.correo.strip().casefold()
    if not registrado or ingresado != registrado:
        raise HTTPException(
            status_code=403,
            detail="El correo no coincide con el apoderado registrado",
        )

    token, expira = crear_token_delegado(
        str(apoderado["apoderado_id"]),
        apoderado["apoderado_rol"],
        str(usuario["id"]),
    )
    # En producción este token se envía por correo. En la demo queda en el
    # log del servidor para poder copiarlo aunque EXPOSE_DELEGATED_TOKEN=false.
    log.warning(
        "Acceso delegado generado: estudiante=%s apoderado=%s expira=%s token=%s",
        usuario["id"],
        apoderado["apoderado_id"],
        expira.isoformat(),
        token,
    )

    return AccesoDelegadoOut(
        mensaje=(
            "Token delegado generado. En producción se enviaría únicamente "
            "al correo del apoderado."
        ),
        expira_en=expira,
        access_token=token if config.EXPOSE_DELEGATED_TOKEN else None,
    )
