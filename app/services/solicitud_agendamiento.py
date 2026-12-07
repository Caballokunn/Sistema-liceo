from datetime import datetime, timedelta
from uuid import UUID

from psycopg import Connection

from app.services.agenda import obtenerEncargadoConvivencia
from app.services.cita import (
    insertarCita,
    obtenerCitaPorId,
    validarDisponibilidad,
)
from app.services.notificacion import (
    formatearFechaHora,
    notificarUsuarios,
    obtenerUsuariosConvivencia,
    obtenerUsuariosPorIds,
)
from app.services.permisos import clasificarUsuario


COLUMNAS_SOLICITUD = """
    s.id,
    s.solicitante_id,
    CONCAT_WS(' ', su.nombre, su.apellido1) AS solicitante_nombre,
    su.rut AS solicitante_rut,
    r.nombre AS solicitante_rol,
    d.nombre AS solicitante_departamento,
    s.tipo_solicitud,
    s.solicitud_inicial,
    s.motivo_detallado,
    s.gravedad,
    s.estado,
    s.modalidad,
    s.fecha_creacion,
    COALESCE((
        SELECT json_agg(json_build_object(
            'id', c.id,
            'solicitud_id', c.solicitud_id,
            'solicitante_id', s.solicitante_id,
            'solicitante_nombre', CONCAT_WS(' ', su.nombre, su.apellido1),
            'modalidad', c.modalidad,
            'url_reunion', c.url_reunion,
            'hora_inicio', c.hora_inicio,
            'hora_fin', c.hora_fin,
            'estado', c.estado,
            'participantes', COALESCE((
                SELECT json_agg(json_build_object(
                    'usuario_id', cp.usuario_id,
                    'nombre', pu.nombre,
                    'apellido1', pu.apellido1,
                    'rut', pu.rut,
                    'rol_en_cita', cp.rol_en_cita,
                    'asiste', cp.asiste
                ) ORDER BY pu.apellido1, pu.nombre, pu.id)
                FROM cita_participantes cp
                JOIN usuarios pu ON pu.id = cp.usuario_id
                WHERE cp.cita_id = c.id
            ), '[]'::json)
        ) ORDER BY c.hora_inicio, c.id)
        FROM citas c
        WHERE c.solicitud_id = s.id
    ), '[]'::json) AS citas
"""

CAMPOS_EDITABLES_SOLICITUD = {
    "tipo_solicitud",
    "solicitud_inicial",
    "motivo_detallado",
    "gravedad",
    "modalidad",
}


def _conCategoria(fila: dict | None) -> dict | None:
    """Agrega la categoría derivada del solicitante (apoderado, estudiante, ...)."""
    if fila:
        fila["solicitante_categoria"] = clasificarUsuario(
            {
                "rol": fila.get("solicitante_rol"),
                "departamento": fila.get("solicitante_departamento"),
            }
        )
    return fila


def _notificarConvivencia(solicitud: dict, conn: Connection) -> None:
    """Avisa a Convivencia que existe una solicitud pendiente por revisar."""
    destinatarios = [
        usuario
        for usuario in obtenerUsuariosConvivencia(conn)
        if usuario["id"] != solicitud["solicitante_id"]
    ]
    notificarUsuarios(
        destinatarios,
        tipo_notificacion="solicitud_agendamiento",
        titulo="Nueva solicitud de agendamiento",
        mensaje=(
            f"{solicitud['solicitante_nombre'] or 'Un usuario'} generó "
            f"una solicitud de tipo '{solicitud['tipo_solicitud']}'. "
            "Ingresa al sistema para revisarla y agendar la cita."
        ),
        conn=conn,
    )


def insertarSolicitud(cur, datos: dict) -> UUID | None:
    """Inserta una solicitud usando un cursor ya abierto (sin hacer commit).

    Se usa desde el endpoint de solicitudes y al reagendar una cita. Por
    defecto la solicitud queda 'pendiente'; el chat debe enviar
    'no_publicada' para guardar un borrador preliminar.
    """
    cur.execute(
        """
        INSERT INTO solicitudes_agendamiento (
            solicitante_id, tipo_solicitud, solicitud_inicial,
            motivo_detallado, gravedad, estado, modalidad
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        RETURNING id
        """,
        (
            datos["solicitante_id"],
            datos["tipo_solicitud"],
            datos.get("solicitud_inicial"),
            datos.get("motivo_detallado"),
            datos.get("gravedad"),
            datos.get("estado") or "pendiente",
            datos.get("modalidad"),
        ),
    )
    fila = cur.fetchone()
    return fila["id"] if fila else None


def crearSolicitud(datos: dict, conn: Connection) -> dict | None:
    try:
        with conn.cursor() as cur:
            solicitud_id = insertarSolicitud(cur, datos)
        conn.commit()
    except Exception:
        conn.rollback()
        return None

    solicitud = obtenerSolicitudPorId(solicitud_id, conn) if solicitud_id else None
    if solicitud and solicitud["estado"] == "pendiente":
        _notificarConvivencia(solicitud, conn)
    return solicitud


def listarSolicitudes(
    conn: Connection,
    estado: str | None = None,
    solicitante_id: UUID | None = None,
    incluir_no_publicadas: bool = False,
) -> list[dict]:
    filtros = []
    params = []

    if estado:
        filtros.append("s.estado = %s")
        params.append(estado)
    elif not incluir_no_publicadas:
        # Las solicitudes en borrador no aparecen en el listado general.
        filtros.append("s.estado <> 'no_publicada'")

    if solicitante_id:
        filtros.append("s.solicitante_id = %s")
        params.append(solicitante_id)

    where_sql = f"WHERE {' AND '.join(filtros)}" if filtros else ""

    with conn.cursor() as cur:
        cur.execute(
            f"""
            SELECT {COLUMNAS_SOLICITUD}
            FROM solicitudes_agendamiento s
            JOIN usuarios su ON su.id = s.solicitante_id
            JOIN roles r ON r.id = su.rol_id
            LEFT JOIN departamentos d ON d.id = su.departamento_id
            {where_sql}
            ORDER BY s.fecha_creacion DESC, s.id DESC
            """,
            params,
        )
        return [_conCategoria(fila) for fila in cur.fetchall()]


def obtenerSolicitudPorId(solicitud_id: UUID, conn: Connection) -> dict | None:
    with conn.cursor() as cur:
        cur.execute(
            f"""
            SELECT {COLUMNAS_SOLICITUD}
            FROM solicitudes_agendamiento s
            JOIN usuarios su ON su.id = s.solicitante_id
            JOIN roles r ON r.id = su.rol_id
            LEFT JOIN departamentos d ON d.id = su.departamento_id
            WHERE s.id = %s
            """,
            (solicitud_id,),
        )
        return _conCategoria(cur.fetchone())


def actualizarSolicitud(
    solicitud_id: UUID,
    datos: dict,
    conn: Connection,
) -> tuple[dict | None, str]:
    """Edita una solicitud mientras siga siendo un borrador no publicado."""
    campos = {
        k: v
        for k, v in datos.items()
        if k in CAMPOS_EDITABLES_SOLICITUD and v is not None
    }
    if not campos:
        return None, "No se enviaron cambios para la solicitud"

    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT estado FROM solicitudes_agendamiento WHERE id = %s",
                (solicitud_id,),
            )
            actual = cur.fetchone()
            if not actual:
                conn.rollback()
                return None, "Solicitud no encontrada"
            if actual["estado"] != "no_publicada":
                conn.rollback()
                return (
                    None,
                    "Solo se pueden editar solicitudes en estado 'no_publicada'",
                )

            set_sql = ", ".join(f"{columna} = %s" for columna in campos)
            cur.execute(
                f"UPDATE solicitudes_agendamiento SET {set_sql} WHERE id = %s",
                list(campos.values()) + [solicitud_id],
            )

        conn.commit()
    except Exception:
        conn.rollback()
        return None, "Error al actualizar la solicitud"

    return obtenerSolicitudPorId(solicitud_id, conn), ""


def publicarSolicitud(
    solicitud_id: UUID,
    conn: Connection,
) -> tuple[dict | None, str]:
    """Pasa una solicitud de 'no_publicada' a 'pendiente'."""
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE solicitudes_agendamiento
                SET estado = 'pendiente'
                WHERE id = %s AND estado = 'no_publicada'
                RETURNING id
                """,
                (solicitud_id,),
            )
            actualizada = cur.fetchone()
            if not actualizada:
                cur.execute(
                    "SELECT estado FROM solicitudes_agendamiento WHERE id = %s",
                    (solicitud_id,),
                )
                existe = cur.fetchone()
                conn.rollback()
                if not existe:
                    return None, "Solicitud no encontrada"
                return (
                    None,
                    "Solo se pueden publicar solicitudes en estado 'no_publicada'",
                )

        conn.commit()
    except Exception:
        conn.rollback()
        return None, "Error al publicar la solicitud"

    solicitud = obtenerSolicitudPorId(solicitud_id, conn)
    if solicitud:
        _notificarConvivencia(solicitud, conn)

    return solicitud, ""


def responderSolicitud(
    solicitud_id: UUID,
    datos: dict,
    conn: Connection,
) -> tuple[dict | None, str]:
    """Aprueba, modifica o rechaza una solicitud pendiente.

    Al aprobar o modificar se crea la cita con la fecha, hora y duración
    indicadas. El encargado que responde y el solicitante se agregan como
    participantes.
    """
    decision = datos["decision"]
    encargado_id = datos["encargado_id"]

    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT estado, solicitante_id, modalidad
                FROM solicitudes_agendamiento
                WHERE id = %s
                """,
                (solicitud_id,),
            )
            actual = cur.fetchone()
            if not actual:
                conn.rollback()
                return None, "Solicitud no encontrada"
            if actual["estado"] != "pendiente":
                conn.rollback()
                return (
                    None,
                    "Solo se pueden responder solicitudes en estado 'pendiente'",
                )

            encargado = obtenerEncargadoConvivencia(encargado_id, conn)
            if not encargado:
                conn.rollback()
                return (
                    None,
                    "El usuario que responde no existe o no pertenece al "
                    "departamento 'Convivencia Escolar'",
                )

            cita_id = None
            if decision == "rechazar":
                nuevo_estado = "rechazada"
            else:
                if (
                    datos.get("fecha") is None
                    or datos.get("hora_inicio") is None
                    or datos.get("duracion_minutos") is None
                ):
                    conn.rollback()
                    return (
                        None,
                        "Debe enviar fecha, hora_inicio y duracion_minutos",
                    )

                hora_inicio = datetime.combine(
                    datos["fecha"],
                    datos["hora_inicio"],
                )
                hora_fin = hora_inicio + timedelta(minutes=datos["duracion_minutos"])

                participantes = [
                    {
                        "usuario_id": encargado_id,
                        "rol_en_cita": "encargado",
                        "asiste": False,
                    }
                ]
                if actual["solicitante_id"] != encargado_id:
                    participantes.append(
                        {
                            "usuario_id": actual["solicitante_id"],
                            "rol_en_cita": "solicitante",
                            "asiste": False,
                        }
                    )

                error = validarDisponibilidad(
                    cur,
                    solicitud_id,
                    hora_inicio,
                    hora_fin,
                    participantes,
                )
                if error:
                    conn.rollback()
                    return None, error

                cita_id = insertarCita(
                    cur,
                    {
                        "solicitud_id": solicitud_id,
                        "modalidad": datos.get("modalidad") or actual["modalidad"],
                        "url_reunion": datos.get("url_reunion"),
                        "hora_inicio": hora_inicio,
                        "hora_fin": hora_fin,
                        "estado": "programada",
                        "participantes": participantes,
                    },
                )
                if not cita_id:
                    conn.rollback()
                    return None, "No se pudo crear la cita de la solicitud"

                nuevo_estado = "aprobada"

            cur.execute(
                "UPDATE solicitudes_agendamiento SET estado = %s WHERE id = %s",
                (nuevo_estado, solicitud_id),
            )

        conn.commit()
    except Exception:
        conn.rollback()
        return None, "Error al responder la solicitud"

    mensajes = {
        "aprobar": "Solicitud aprobada y cita creada exitosamente",
        "modificar": "Solicitud modificada y cita creada con la nueva fecha",
        "rechazar": "Solicitud rechazada exitosamente",
    }

    solicitud = obtenerSolicitudPorId(solicitud_id, conn)
    cita = obtenerCitaPorId(cita_id, conn) if cita_id else None

    if solicitud:
        if decision == "rechazar":
            titulo = "Solicitud de agendamiento rechazada"
            mensaje = "Tu solicitud de agendamiento fue rechazada."
        else:
            estado_texto = "aprobada" if decision == "aprobar" else "modificada"
            titulo = f"Solicitud de agendamiento {estado_texto}"
            mensaje = f"Tu solicitud fue {estado_texto}."
            if cita:
                mensaje += (
                    " La cita quedó programada para el "
                    f"{formatearFechaHora(cita['hora_inicio'])} "
                    f"hasta {formatearFechaHora(cita['hora_fin'])}."
                )

        notificarUsuarios(
            obtenerUsuariosPorIds([solicitud["solicitante_id"]], conn),
            tipo_notificacion="solicitud_agendamiento",
            titulo=titulo,
            mensaje=mensaje,
            conn=conn,
        )

    return (
        {
            "mensaje": mensajes[decision],
            "solicitud": solicitud,
            "cita": cita,
        },
        "",
    )


def eliminarSolicitud(solicitud_id: UUID, conn: Connection) -> bool:
    """Elimina la solicitud; sus citas se eliminan por la FK en cascada."""
    try:
        with conn.cursor() as cur:
            cur.execute(
                "DELETE FROM solicitudes_agendamiento WHERE id = %s RETURNING id",
                (solicitud_id,),
            )
            eliminada = cur.fetchone() is not None
        conn.commit()
        return eliminada
    except Exception:
        conn.rollback()
        return False
