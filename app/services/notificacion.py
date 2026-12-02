import logging
from uuid import UUID

from psycopg import Connection

from app.config import DEPARTAMENTO_CONVIVENCIA


log = logging.getLogger("notificacion")

COLUMNAS = """
    n.id, n.receptor_id,
    CONCAT_WS(' ', u.nombre, u.apellido1) AS receptor_nombre,
    n.correo_receptor, n.tipo_notificacion, n.titulo, n.mensaje,
    n.leido, n.estado_envio, n.fecha_creacion
"""


def _seleccionarUsuarios(
    conn: Connection,
    where_sql: str,
    params: list,
) -> list[dict]:
    with conn.cursor() as cur:
        cur.execute(
            f"""
            SELECT u.id, u.correo,
                   CONCAT_WS(' ', u.nombre, u.apellido1) AS nombre
            FROM usuarios u
            {where_sql}
            ORDER BY u.apellido1, u.nombre, u.id
            """,
            params,
        )
        return cur.fetchall()


def obtenerUsuariosPorIds(ids: list[UUID], conn: Connection) -> list[dict]:
    ids = list(dict.fromkeys(i for i in ids if i))
    if not ids:
        return []
    return _seleccionarUsuarios(conn, "WHERE u.id = ANY(%s)", [ids])


def obtenerUsuariosPorDepartamento(
    departamento_id: int,
    conn: Connection,
) -> list[dict]:
    return _seleccionarUsuarios(
        conn,
        "WHERE u.departamento_id = %s",
        [departamento_id],
    )


def obtenerUsuariosPorNombreDepartamento(
    nombre: str,
    conn: Connection,
) -> list[dict]:
    return _seleccionarUsuarios(
        conn,
        """
        JOIN departamentos d ON d.id = u.departamento_id
        WHERE lower(trim(d.nombre)) = lower(%s)
        """,
        [nombre],
    )


def obtenerUsuariosConvivencia(conn: Connection) -> list[dict]:
    return obtenerUsuariosPorNombreDepartamento(
        DEPARTAMENTO_CONVIVENCIA,
        conn,
    )


def obtenerUsuariosPorRoles(roles_ids: list[int], conn: Connection) -> list[dict]:
    roles_ids = list(dict.fromkeys(r for r in roles_ids if r is not None))
    if not roles_ids:
        return []
    return _seleccionarUsuarios(conn, "WHERE u.rol_id = ANY(%s)", [roles_ids])


def obtenerTodosLosUsuarios(conn: Connection) -> list[dict]:
    return _seleccionarUsuarios(conn, "", [])


def formatearFechaHora(valor) -> str:
    if not valor:
        return "sin fecha"
    return valor.strftime("%d-%m-%Y %H:%M")


def insertarNotificacion(cur, datos: dict) -> int | None:
    """Inserta una notificación usando un cursor ya abierto (sin commit)."""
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
    fila = cur.fetchone()
    return fila["id"] if fila else None


def notificarUsuarios(
    usuarios: list[dict] | None,
    tipo_notificacion: str,
    titulo: str,
    mensaje: str | None,
    conn: Connection,
) -> int:
    """Crea una notificación por cada usuario indicado.

    Se usa después de confirmar la operación principal. Un fallo al crear una
    notificación no revierte la operación: se aísla con un savepoint y se
    registra en el log.
    """
    vistos: set[UUID] = set()
    titulo = (titulo or "")[:200]
    mensaje = mensaje[:1000] if mensaje else None
    tipo_notificacion = (tipo_notificacion or "")[:50]
    creadas = 0

    try:
        with conn.cursor() as cur:
            for usuario in usuarios or []:
                receptor_id = usuario.get("id") or usuario.get("usuario_id")
                if not receptor_id or receptor_id in vistos:
                    continue
                vistos.add(receptor_id)

                cur.execute("SAVEPOINT notificacion")
                try:
                    insertarNotificacion(
                        cur,
                        {
                            "receptor_id": receptor_id,
                            "correo_receptor": usuario.get("correo"),
                            "tipo_notificacion": tipo_notificacion,
                            "titulo": titulo,
                            "mensaje": mensaje,
                            "leido": False,
                            "estado_envio": "pendiente",
                        },
                    )
                    cur.execute("RELEASE SAVEPOINT notificacion")
                    creadas += 1
                except Exception:
                    cur.execute("ROLLBACK TO SAVEPOINT notificacion")
                    log.exception(
                        "No se pudo crear la notificacion para el usuario %s",
                        receptor_id,
                    )
        conn.commit()
    except Exception:
        try:
            conn.rollback()
        except Exception:
            pass
        log.exception("No se pudieron crear las notificaciones")
        return 0

    return creadas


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
            notificacion_id = insertarNotificacion(cur, datos)
        if not notificacion_id:
            conn.rollback()
            return None
        conn.commit()
        return obtenerNotificacionPorId(notificacion_id, conn)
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
