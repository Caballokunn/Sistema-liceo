from datetime import datetime
from uuid import UUID

from psycopg import Connection

import app.config as config
from app.services.notificacion import (
    formatearFechaHora,
    notificarUsuarios,
    obtenerUsuariosConvivencia,
    obtenerUsuariosPorIds,
)


COLUMNAS_CITA = """
    c.id,
    c.solicitud_id,
    s.solicitante_id,
    CONCAT_WS(' ', su.nombre, su.apellido1) AS solicitante_nombre,
    c.modalidad,
    c.url_reunion,
    c.hora_inicio,
    c.hora_fin,
    c.estado,
    COALESCE((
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
    ), '[]'::json) AS participantes
"""

CAMPOS_EDITABLES_CITA = {
    "modalidad",
    "url_reunion",
    "hora_inicio",
    "hora_fin",
    "estado",
}


def validarDisponibilidad(
    cur,
    solicitud_id: UUID,
    hora_inicio: datetime,
    hora_fin: datetime,
    participantes: list[dict] | None = None,
    excluir_cita_id: int | None = None,
) -> str | None:
    """Valida el horario laboral y los solapamientos de una cita.

    Revisa que la cita quede dentro del horario configurado, de lunes a
    viernes, y que ninguno de los involucrados (solicitante y participantes)
    tenga otra cita `programada` en el mismo rango.

    Devuelve un mensaje de error o None si el horario está disponible.
    """
    try:
        if hora_fin <= hora_inicio:
            return "hora_fin debe ser posterior a hora_inicio"
    except TypeError:
        return "hora_inicio y hora_fin deben usar la misma zona horaria"

    if hora_inicio.date() != hora_fin.date():
        return "La cita debe comenzar y terminar el mismo día"
    if hora_inicio.weekday() >= 5:
        return "Solo se pueden agendar citas de lunes a viernes"
    if (
        hora_inicio.time() < config.CITA_HORA_INICIO
        or hora_fin.time() > config.CITA_HORA_FIN
    ):
        return (
            "El horario permitido es de "
            f"{config.CITA_HORA_INICIO.strftime('%H:%M')} a "
            f"{config.CITA_HORA_FIN.strftime('%H:%M')}"
        )

    cur.execute(
        "SELECT solicitante_id FROM solicitudes_agendamiento WHERE id = %s",
        (solicitud_id,),
    )
    solicitud = cur.fetchone()
    if not solicitud:
        return "Solicitud no encontrada"

    usuarios = [solicitud["solicitante_id"]]
    for participante in participantes or []:
        usuario_id = participante["usuario_id"]
        if usuario_id not in usuarios:
            usuarios.append(usuario_id)

    marcadores = ", ".join(["%s"] * len(usuarios))
    consulta = f"""
        SELECT DISTINCT c.id
        FROM citas c
        JOIN solicitudes_agendamiento s ON s.id = c.solicitud_id
        LEFT JOIN cita_participantes cp ON cp.cita_id = c.id
        WHERE c.estado = 'programada'
          AND c.hora_inicio < %s
          AND c.hora_fin > %s
          AND (s.solicitante_id IN ({marcadores}) OR cp.usuario_id IN ({marcadores}))
    """
    params = [hora_fin, hora_inicio] + usuarios + usuarios
    if excluir_cita_id is not None:
        consulta += " AND c.id <> %s"
        params.append(excluir_cita_id)

    cur.execute(consulta, params)
    conflicto = cur.fetchone()
    if conflicto:
        return (
            "El horario seleccionado no está disponible: se superpone con "
            f"la cita {conflicto['id']} de uno de los involucrados"
        )

    return None


def _insertarParticipantes(cur, cita_id: int, participantes: list[dict] | None) -> None:
    """Sincroniza los participantes conservando la asistencia ya confirmada.

    Solo se eliminan los participantes que ya no vienen en la lista. Si
    `asiste` llega como None se mantiene el valor existente (o false en un
    participante nuevo).
    """
    participantes = participantes or []
    ids = [participante["usuario_id"] for participante in participantes]

    if ids:
        cur.execute(
            """
            DELETE FROM cita_participantes
            WHERE cita_id = %s AND usuario_id <> ALL(%s)
            """,
            (cita_id, ids),
        )
    else:
        cur.execute("DELETE FROM cita_participantes WHERE cita_id = %s", (cita_id,))

    for participante in participantes:
        asiste = participante.get("asiste")
        cur.execute(
            """
            INSERT INTO cita_participantes (cita_id, usuario_id, rol_en_cita, asiste)
            VALUES (%s, %s, %s, COALESCE(%s, false))
            ON CONFLICT (cita_id, usuario_id)
            DO UPDATE SET
                rol_en_cita = EXCLUDED.rol_en_cita,
                asiste = COALESCE(%s, cita_participantes.asiste)
            """,
            (
                cita_id,
                participante["usuario_id"],
                participante.get("rol_en_cita"),
                asiste,
                asiste,
            ),
        )


def insertarCita(cur, datos: dict) -> int | None:
    """Inserta una cita usando un cursor ya abierto (sin hacer commit).

    Se usa tanto desde el endpoint de citas como al aprobar una solicitud.
    Devuelve el id generado o None.
    """
    cur.execute(
        """
        INSERT INTO citas (
            solicitud_id, modalidad, url_reunion,
            hora_inicio, hora_fin, estado
        )
        VALUES (%s, %s, %s, %s, %s, %s)
        RETURNING id
        """,
        (
            datos["solicitud_id"],
            datos.get("modalidad"),
            datos.get("url_reunion"),
            datos["hora_inicio"],
            datos["hora_fin"],
            datos.get("estado") or "programada",
        ),
    )
    fila = cur.fetchone()
    if not fila:
        return None

    cita_id = fila["id"]
    _insertarParticipantes(cur, cita_id, datos.get("participantes"))
    return cita_id


def crearCita(datos: dict, conn: Connection) -> tuple[dict | None, str]:
    datos = dict(datos)
    participantes = datos.pop("participantes", [])

    try:
        with conn.cursor() as cur:
            error = validarDisponibilidad(
                cur,
                datos["solicitud_id"],
                datos["hora_inicio"],
                datos["hora_fin"],
                participantes,
            )
            if error:
                conn.rollback()
                return None, error

            cita_id = insertarCita(cur, {**datos, "participantes": participantes})
        conn.commit()
    except Exception:
        conn.rollback()
        return None, "Error al crear la cita"

    if not cita_id:
        return None, "No se pudo crear la cita"

    cita = obtenerCitaPorId(cita_id, conn)
    if not cita:
        return None, "No se pudo obtener la cita creada"

    ids = [cita.get("solicitante_id")]
    ids += [p["usuario_id"] for p in cita.get("participantes", [])]
    notificarUsuarios(
        obtenerUsuariosPorIds(ids, conn),
        tipo_notificacion="cita",
        titulo="Nueva cita programada",
        mensaje=(
            "Se programó una cita para el "
            f"{formatearFechaHora(cita['hora_inicio'])} "
            f"hasta {formatearFechaHora(cita['hora_fin'])}. "
            f"Modalidad: {cita.get('modalidad') or 'no especificada'}."
        ),
        conn=conn,
    )
    return cita, ""


def listarCitas(
    conn: Connection,
    estado: str | None = None,
    solicitud_id: UUID | None = None,
    solicitante_id: UUID | None = None,
    incluir_no_publicadas: bool = False,
) -> list[dict]:
    filtros = []
    params = []

    if estado:
        filtros.append("c.estado = %s")
        params.append(estado)
    if solicitud_id:
        filtros.append("c.solicitud_id = %s")
        params.append(solicitud_id)
    if solicitante_id:
        filtros.append("s.solicitante_id = %s")
        params.append(solicitante_id)
    if not incluir_no_publicadas:
        # Una cita vinculada a un borrador tampoco debe exponerse en el listado.
        filtros.append("s.estado <> 'no_publicada'")

    where_sql = f"WHERE {' AND '.join(filtros)}" if filtros else ""

    with conn.cursor() as cur:
        cur.execute(
            f"""
            SELECT {COLUMNAS_CITA}
            FROM citas c
            JOIN solicitudes_agendamiento s ON s.id = c.solicitud_id
            JOIN usuarios su ON su.id = s.solicitante_id
            {where_sql}
            ORDER BY c.hora_inicio DESC, c.id DESC
            """,
            params,
        )
        return cur.fetchall()


def obtenerCitaPorId(cita_id: int, conn: Connection) -> dict | None:
    with conn.cursor() as cur:
        cur.execute(
            f"""
            SELECT {COLUMNAS_CITA}
            FROM citas c
            JOIN solicitudes_agendamiento s ON s.id = c.solicitud_id
            JOIN usuarios su ON su.id = s.solicitante_id
            WHERE c.id = %s
            """,
            (cita_id,),
        )
        return cur.fetchone()


def actualizarCita(
    cita_id: int,
    datos: dict,
    conn: Connection,
) -> tuple[dict | None, str]:
    datos = dict(datos)
    participantes_enviados = "participantes" in datos
    participantes = datos.pop("participantes", None)
    campos = {
        k: v
        for k, v in datos.items()
        if k in CAMPOS_EDITABLES_CITA and v is not None
    }

    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT solicitud_id, hora_inicio, hora_fin, estado
                FROM citas
                WHERE id = %s
                """,
                (cita_id,),
            )
            actual = cur.fetchone()
            if not actual:
                conn.rollback()
                return None, "Cita no encontrada"

            hora_inicio = campos.get("hora_inicio", actual["hora_inicio"])
            hora_fin = campos.get("hora_fin", actual["hora_fin"])

            requiere_validacion = (
                "hora_inicio" in campos
                or "hora_fin" in campos
                or participantes_enviados
                or campos.get("estado") == "programada"
            )
            if requiere_validacion:
                if participantes_enviados:
                    participantes_validar = participantes or []
                else:
                    cur.execute(
                        "SELECT usuario_id FROM cita_participantes WHERE cita_id = %s",
                        (cita_id,),
                    )
                    participantes_validar = cur.fetchall()

                error = validarDisponibilidad(
                    cur,
                    actual["solicitud_id"],
                    hora_inicio,
                    hora_fin,
                    participantes_validar,
                    excluir_cita_id=cita_id,
                )
                if error:
                    conn.rollback()
                    return None, error

            if campos:
                set_sql = ", ".join(f"{columna} = %s" for columna in campos)
                cur.execute(
                    f"UPDATE citas SET {set_sql} WHERE id = %s",
                    list(campos.values()) + [cita_id],
                )

            if participantes_enviados:
                _insertarParticipantes(cur, cita_id, participantes)

        conn.commit()
    except Exception:
        conn.rollback()
        return None, "Error al actualizar la cita"

    cita = obtenerCitaPorId(cita_id, conn)
    if not cita:
        return None, "Cita no encontrada"
    return cita, ""


def confirmarAsistencia(
    cita_id: int,
    usuario_id: UUID,
    asiste: bool,
    conn: Connection,
) -> tuple[dict | None, str]:
    """Confirma o retira la asistencia del usuario autenticado a una cita.

    El usuario debe ser participante de la cita o su solicitante. Solo se
    admiten citas en estado 'programada'.
    """
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT c.estado, s.solicitante_id
                FROM citas c
                JOIN solicitudes_agendamiento s ON s.id = c.solicitud_id
                WHERE c.id = %s
                """,
                (cita_id,),
            )
            cita = cur.fetchone()
            if not cita:
                conn.rollback()
                return None, "Cita no encontrada"
            if cita["estado"] != "programada":
                conn.rollback()
                return None, "Solo se puede confirmar asistencia de citas programadas"

            cur.execute(
                """
                UPDATE cita_participantes
                SET asiste = %s
                WHERE cita_id = %s AND usuario_id = %s
                RETURNING cita_id
                """,
                (asiste, cita_id, usuario_id),
            )
            actualizado = cur.fetchone()

            if not actualizado:
                if cita["solicitante_id"] != usuario_id:
                    conn.rollback()
                    return None, "No eres participante de esta cita"

                # El solicitante puede confirmar aunque no tenga fila propia.
                cur.execute(
                    """
                    INSERT INTO cita_participantes (
                        cita_id, usuario_id, rol_en_cita, asiste
                    )
                    VALUES (%s, %s, 'solicitante', %s)
                    """,
                    (cita_id, usuario_id, asiste),
                )

        conn.commit()
    except Exception:
        conn.rollback()
        return None, "Error al confirmar la asistencia"

    cita = obtenerCitaPorId(cita_id, conn)
    if not cita:
        return None, "Cita no encontrada"
    return cita, ""


def eliminarCita(cita_id: int, conn: Connection) -> bool:
    try:
        with conn.cursor() as cur:
            cur.execute(
                "DELETE FROM citas WHERE id = %s RETURNING id",
                (cita_id,),
            )
            eliminado = cur.fetchone() is not None
        conn.commit()
        return eliminado
    except Exception:
        conn.rollback()
        return False


def reagendarCita(
    cita_id: int,
    datos: dict,
    conn: Connection,
) -> tuple[dict | None, str]:
    """Marca la cita como reagendada y crea una nueva solicitud enlazada.

    La nueva solicitud apunta a la solicitud original mediante
    `solicitud_inicial`, de modo que se conserva la trazabilidad del
    reagendamiento.
    """
    # Import local para evitar el ciclo cita -> solicitud -> cita.
    from app.services.solicitud_agendamiento import (
        insertarSolicitud,
        obtenerSolicitudPorId,
    )

    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    c.id,
                    c.estado,
                    c.modalidad,
                    s.id AS solicitud_id,
                    s.solicitante_id,
                    COALESCE(s.solicitud_inicial, s.id) AS solicitud_raiz
                FROM citas c
                JOIN solicitudes_agendamiento s ON s.id = c.solicitud_id
                WHERE c.id = %s
                """,
                (cita_id,),
            )
            cita = cur.fetchone()
            if not cita:
                conn.rollback()
                return None, "Cita no encontrada"
            if cita["estado"] != "programada":
                conn.rollback()
                return (
                    None,
                    "Solo se pueden reagendar citas en estado 'programada'",
                )

            nueva_solicitud_id = insertarSolicitud(
                cur,
                {
                    "solicitante_id": cita["solicitante_id"],
                    "tipo_solicitud": "reagendamiento",
                    "solicitud_inicial": cita["solicitud_raiz"],
                    "motivo_detallado": datos.get("motivo_detallado"),
                    "gravedad": datos.get("gravedad"),
                    "modalidad": datos.get("modalidad") or cita["modalidad"],
                    "estado": "pendiente",
                },
            )
            if not nueva_solicitud_id:
                conn.rollback()
                return None, "No se pudo crear la solicitud de reagendamiento"

            cur.execute(
                "UPDATE citas SET estado = 'reagendada' WHERE id = %s",
                (cita_id,),
            )

        conn.commit()
    except Exception as exc:
        conn.rollback()
        return None, f"Error al reagendar la cita: {exc}"

    cita_anterior = obtenerCitaPorId(cita_id, conn)
    solicitud = obtenerSolicitudPorId(nueva_solicitud_id, conn)

    if cita_anterior and solicitud:
        ids = [cita_anterior.get("solicitante_id")]
        ids += [p["usuario_id"] for p in cita_anterior.get("participantes", [])]
        destinatarios = obtenerUsuariosPorIds(ids, conn)
        destinatarios += obtenerUsuariosConvivencia(conn)
        notificarUsuarios(
            destinatarios,
            tipo_notificacion="cita",
            titulo="Cita reagendada",
            mensaje=(
                "La cita del "
                f"{formatearFechaHora(cita_anterior['hora_inicio'])} "
                "fue marcada para reagendar. Se creó una nueva solicitud "
                "pendiente para "
                f"{solicitud['solicitante_nombre'] or 'el solicitante'}."
            ),
            conn=conn,
        )

    return (
        {
            "cita_anterior": cita_anterior,
            "solicitud": solicitud,
        },
        "Solicitud de reagendamiento creada exitosamente",
    )
