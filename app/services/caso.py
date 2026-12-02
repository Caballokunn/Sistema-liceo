from uuid import UUID
from psycopg import Connection

from app.services.notificacion import (
    notificarUsuarios,
    obtenerUsuariosPorDepartamento,
    obtenerUsuariosPorIds,
)


COLUMNAS_CASO = """
    c.id,
    c.departamento_id,
    d.nombre AS departamento_nombre,
    c.encargado_id,
    CONCAT_WS(' ', u.nombre, u.apellido1) AS encargado_nombre,
    c.tipo_caso,
    c.titulo,
    c.descripcion,
    c.prioridad,
    c.estado,
    c.fecha_creacion,
    COALESCE((
        SELECT json_agg(json_build_object(
            'usuario_id', cp.usuario_id,
            'nombre', pu.nombre,
            'apellido1', pu.apellido1,
            'rut', pu.rut,
            'rol_en_caso', cp.rol_en_caso
        ) ORDER BY pu.apellido1, pu.nombre, pu.id)
        FROM caso_participantes cp
        JOIN usuarios pu ON pu.id = cp.usuario_id
        WHERE cp.caso_id = c.id
    ), '[]'::json) AS participantes
"""


def _formatearFolio(caso_id: int, fecha_creacion) -> str:
    anio = fecha_creacion.year if fecha_creacion else 2026
    return f"CASO-{anio}-{caso_id:04d}"


def _guardarParticipantes(cur, caso_id: int, participantes: list[dict]) -> None:
    """Reemplaza la lista completa de participantes de un caso."""
    cur.execute("DELETE FROM caso_participantes WHERE caso_id = %s", (caso_id,))
    for participante in participantes:
        cur.execute(
            """
            INSERT INTO caso_participantes (caso_id, usuario_id, rol_en_caso)
            VALUES (%s, %s, %s)
            ON CONFLICT (caso_id, usuario_id)
            DO UPDATE SET rol_en_caso = EXCLUDED.rol_en_caso
            """,
            (
                caso_id,
                participante["usuario_id"],
                participante.get("rol_en_caso"),
            ),
        )


def crearCaso(datos: dict, conn: Connection) -> dict | None:
    datos = dict(datos)
    participantes = datos.pop("participantes", [])
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO casos (
                    departamento_id, encargado_id, tipo_caso,
                    titulo, descripcion, prioridad, estado
                )
                VALUES (%s, %s, %s, %s, %s, %s, 'Nuevo')
                RETURNING id, departamento_id, encargado_id, tipo_caso,
                          titulo, descripcion, prioridad, estado, fecha_creacion
                """,
                (
                    datos["departamento_id"],
                    datos.get("encargado_id"),
                    datos["tipo_caso"],
                    datos["titulo"],
                    datos.get("descripcion"),
                    datos.get("prioridad", "media"),
                ),
            )
            caso = cur.fetchone()
            if not caso:
                conn.rollback()
                return None

            _guardarParticipantes(cur, caso["id"], participantes)

        conn.commit()
    except Exception:
        conn.rollback()
        return None

    caso_creado = obtenerCasoPorId(caso["id"], conn)
    if caso_creado:
        ids = []
        if caso_creado.get("encargado_id"):
            ids.append(caso_creado["encargado_id"])
        ids += [p["usuario_id"] for p in caso_creado.get("participantes", [])]

        destinatarios = obtenerUsuariosPorIds(ids, conn)
        if not caso_creado.get("encargado_id"):
            destinatarios += obtenerUsuariosPorDepartamento(
                caso_creado["departamento_id"],
                conn,
            )

        notificarUsuarios(
            destinatarios,
            tipo_notificacion="caso",
            titulo=f"Nuevo caso {caso_creado['folio']}",
            mensaje=(
                f"Se registró el caso '{caso_creado['titulo']}' "
                f"({caso_creado['tipo_caso']}) con prioridad "
                f"{caso_creado['prioridad']} en "
                f"{caso_creado.get('departamento_nombre') or 'el departamento asignado'}."
            ),
            conn=conn,
        )

    return caso_creado


def listarCasos(
    conn: Connection,
    estado: str | None = None,
    departamento_id: int | None = None,
    encargado_id: UUID | None = None,
) -> list[dict]:
    filtros = []
    params = []

    if estado:
        filtros.append("c.estado = %s")
        params.append(estado)
    if departamento_id:
        filtros.append("c.departamento_id = %s")
        params.append(departamento_id)
    if encargado_id:
        filtros.append("c.encargado_id = %s")
        params.append(encargado_id)

    where_sql = f"WHERE {' AND '.join(filtros)}" if filtros else ""

    with conn.cursor() as cur:
        cur.execute(
            f"""
            SELECT {COLUMNAS_CASO}
            FROM casos c
            LEFT JOIN departamentos d ON d.id = c.departamento_id
            LEFT JOIN usuarios u ON u.id = c.encargado_id
            {where_sql}
            ORDER BY c.fecha_creacion DESC
            """,
            params,
        )
        filas = cur.fetchall()

    for fila in filas:
        fila["folio"] = _formatearFolio(fila["id"], fila["fecha_creacion"])
    return filas


def obtenerCasoPorId(caso_id: int, conn: Connection) -> dict | None:
    with conn.cursor() as cur:
        cur.execute(
            f"""
            SELECT {COLUMNAS_CASO}
            FROM casos c
            LEFT JOIN departamentos d ON d.id = c.departamento_id
            LEFT JOIN usuarios u ON u.id = c.encargado_id
            WHERE c.id = %s
            """,
            (caso_id,),
        )
        caso = cur.fetchone()

    if caso:
        caso["folio"] = _formatearFolio(caso["id"], caso["fecha_creacion"])
    return caso


def actualizarCaso(
    caso_id: int,
    datos: dict,
    conn: Connection,
) -> dict | None:
    datos = dict(datos)
    participantes_enviados = (
        "participantes" in datos and datos["participantes"] is not None
    )
    participantes = datos.pop("participantes", None)
    campos = {k: v for k, v in datos.items() if v is not None}

    if not campos and not participantes_enviados:
        return None

    try:
        with conn.cursor() as cur:
            cur.execute("SELECT id FROM casos WHERE id = %s", (caso_id,))
            if not cur.fetchone():
                conn.rollback()
                return None

            if campos:
                set_sql = ", ".join(f"{col} = %s" for col in campos)
                cur.execute(
                    f"UPDATE casos SET {set_sql} WHERE id = %s",
                    list(campos.values()) + [caso_id],
                )

            if participantes_enviados:
                _guardarParticipantes(cur, caso_id, participantes or [])

        conn.commit()
    except Exception:
        conn.rollback()
        return None

    return obtenerCasoPorId(caso_id, conn)


def cambiarEstadoCaso(caso_id: int, nuevo_estado: str, conn: Connection) -> bool:
    try:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE casos SET estado = %s WHERE id = %s RETURNING id",
                (nuevo_estado, caso_id),
            )
            actualizado = cur.fetchone() is not None
        conn.commit()
        return actualizado
    except Exception:
        conn.rollback()
        return False


def derivarCaso(
    caso_id: int,
    departamento_destino_id: int,
    encargado_destino_id: UUID | None,
    instrucciones: str,
    conn: Connection,
) -> tuple[bool, str]:
    """RF-06: Solo permite derivar casos que estén 'En Proceso'."""
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT estado, descripcion FROM casos WHERE id = %s", (caso_id,))
            caso = cur.fetchone()
            if not caso:
                return False, "Caso no encontrado"
            if caso["estado"] != "En Proceso":
                return False, "Solo se pueden derivar casos en estado 'En Proceso'"

            nueva_desc = (
                f"{caso['descripcion'] or ''}\n\n"
                f"[DERIVACIÓN a Depto. {departamento_destino_id}]: {instrucciones}"
            ).strip()

            cur.execute(
                """
                UPDATE casos
                SET departamento_id = %s,
                    encargado_id = %s,
                    descripcion = %s
                WHERE id = %s
                """,
                (departamento_destino_id, encargado_destino_id, nueva_desc, caso_id),
            )
        conn.commit()
        return True, "Caso derivado exitosamente"
    except Exception as e:
        conn.rollback()
        return False, f"Error al derivar el caso: {str(e)}"


def agregarParticipante(caso_id: int, usuario_id: UUID, rol_en_caso: str, conn: Connection) -> bool:
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO caso_participantes (caso_id, usuario_id, rol_en_caso)
                VALUES (%s, %s, %s)
                ON CONFLICT (caso_id, usuario_id)
                DO UPDATE SET rol_en_caso = EXCLUDED.rol_en_caso
                RETURNING caso_id
                """,
                (caso_id, usuario_id, rol_en_caso),
            )
            ok = cur.fetchone() is not None
        conn.commit()
        return ok
    except Exception:
        conn.rollback()
        return False


def quitarParticipante(
    caso_id: int,
    usuario_id: UUID,
    conn: Connection,
) -> bool:
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                DELETE FROM caso_participantes
                WHERE caso_id = %s AND usuario_id = %s
                RETURNING caso_id
                """,
                (caso_id, usuario_id),
            )
            eliminado = cur.fetchone() is not None
        conn.commit()
        return eliminado
    except Exception:
        conn.rollback()
        return False