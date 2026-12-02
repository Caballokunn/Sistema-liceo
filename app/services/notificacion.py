import logging
from uuid import UUID

from psycopg import Connection


log = logging.getLogger("notificacion")

COLUMNAS = """
    n.id, n.receptor_id,
    CONCAT_WS(' ', u.nombre, u.apellido1) AS receptor_nombre,
    n.correo_receptor, n.tipo_notificacion, n.titulo, n.mensaje,
    n.leido, n.estado_envio, n.fecha_creacion
"""


def listarNotificaciones(
    conn: Connection,
    receptor_id: UUID | None = None,
    leido: bool | None = None,
    tipo_notificacion: str | None = None,
) -> list[dict]:
    filtros: list[str] = []
    params: list = []
    if receptor_id:
        filtros.append("n.receptor_id = %s")
        params.append(receptor_id)
    if leido is not None:
        filtros.append("n.leido = %s")
        params.append(leido)
    if tipo_notificacion:
        filtros.append("n.tipo_notificacion = %s")
        params.append(tipo_notificacion)
    where_sql = f"WHERE {' AND '.join(filtros)}" if filtros else ""

    with conn.cursor() as cur:
        cur.execute(
            f"""
            SELECT {COLUMNAS}
            FROM notificaciones n
            JOIN usuarios u ON u.id = n.receptor_id
            {where_sql}
            ORDER BY n.fecha_creacion DESC, n.id DESC
            """,
            params,
        )
        return cur.fetchall()


def obtenerNotificacionPorId(notificacion_id: int, conn: Connection) -> dict | None:
    with conn.cursor() as cur:
        cur.execute(
            f"""
            SELECT {COLUMNAS}
            FROM notificaciones n
            JOIN usuarios u ON u.id = n.receptor_id
            WHERE n.id = %s
            """,
            (notificacion_id,),
        )
        return cur.fetchone()


def crearNotificacion(datos: dict, conn: Connection) -> dict | None:
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO notificaciones (
                    receptor_id, correo_receptor, tipo_notificacion,
                    titulo, mensaje, leido, estado_envio
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                RETURNING id
                """,
                (
                    datos["receptor_id"],
                    datos.get("correo_receptor"),
                    datos["tipo_notificacion"],
                    datos["titulo"],
                    datos.get("mensaje"),
                    datos.get("leido", False),
                    datos.get("estado_envio", "pendiente"),
                ),
            )
            notificacion = cur.fetchone()
        conn.commit()
        return obtenerNotificacionPorId(notificacion["id"], conn)
    except Exception:
        conn.rollback()
        log.exception("No se pudo crear la notificacion")
        return None


def actualizarNotificacion(notificacion_id: int, datos: dict, conn: Connection) -> dict | None:
    campos = {k: v for k, v in datos.items() if v is not None}
    if not campos:
        return None
    set_sql = ", ".join(f"{col} = %s" for col in campos)
    valores = list(campos.values()) + [notificacion_id]
    try:
        with conn.cursor() as cur:
            cur.execute(
                f"UPDATE notificaciones SET {set_sql} WHERE id = %s RETURNING id",
                valores,
            )
            actualizado = cur.fetchone()
        conn.commit()
        return obtenerNotificacionPorId(notificacion_id, conn) if actualizado else None
    except Exception:
        conn.rollback()
        log.exception("No se pudo actualizar la notificacion %s", notificacion_id)
        return None


def marcarNotificacionLeida(notificacion_id: int, leido: bool, conn: Connection) -> dict | None:
    try:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE notificaciones SET leido = %s WHERE id = %s RETURNING id",
                (leido, notificacion_id),
            )
            actualizado = cur.fetchone()
        conn.commit()
        return obtenerNotificacionPorId(notificacion_id, conn) if actualizado else None
    except Exception:
        conn.rollback()
        return None


def eliminarNotificacion(notificacion_id: int, conn: Connection) -> bool:
    try:
        with conn.cursor() as cur:
            cur.execute(
                "DELETE FROM notificaciones WHERE id = %s RETURNING id",
                (notificacion_id,),
            )
            eliminado = cur.fetchone() is not None
        conn.commit()
        return eliminado
    except Exception:
        conn.rollback()
        return False
