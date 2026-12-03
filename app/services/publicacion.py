import logging
from uuid import UUID

from psycopg import Connection

from app.services.notificacion import (
    notificarUsuarios,
    obtenerTodosLosUsuarios,
    obtenerUsuariosPorRoles,
)


log = logging.getLogger("publicacion")


def _cargarAudiencias(publicacion_id: UUID, conn: Connection) -> list[dict]:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT r.id, r.nombre
            FROM publicacion_audiencias pa
            JOIN roles r ON r.id = pa.rol_objetivo_id
            WHERE pa.publicacion_id = %s
            ORDER BY r.nombre
            """,
            (publicacion_id,),
        )
        return cur.fetchall()


def _notificarPublicacion(publicacion: dict | None, conn: Connection) -> None:
    if not publicacion or not publicacion.get("publicado"):
        return

    roles_ids = [audiencia["id"] for audiencia in publicacion.get("audiencias", [])]
    if roles_ids:
        destinatarios = obtenerUsuariosPorRoles(roles_ids, conn)
    else:
        destinatarios = obtenerTodosLosUsuarios(conn)

    autor_id = publicacion.get("autor_id")
    destinatarios = [
        usuario for usuario in destinatarios if usuario["id"] != autor_id
    ]

    contenido = (publicacion.get("contenido") or "").strip()
    resumen = contenido[:200] + ("..." if len(contenido) > 200 else "")
    if resumen:
        mensaje = (
            f"{publicacion.get('autor_nombre') or 'Un usuario'} publicó: "
            f"{resumen}"
        )
    else:
        mensaje = (
            f"{publicacion.get('autor_nombre') or 'Un usuario'} publicó una "
            "nueva publicación."
        )

    notificarUsuarios(
        destinatarios,
        tipo_notificacion="publicacion",
        titulo=f"Nueva publicación: {publicacion['titulo']}",
        mensaje=mensaje,
        conn=conn,
    )


def crearPublicacion(datos: dict, conn: Connection) -> dict | None:
    audiencias = datos.pop("audiencias_ids", [])
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO publicaciones (
                    autor_id, titulo, contenido, imagen_url,
                    categoria, publicado
                )
                VALUES (%s, %s, %s, %s, %s, %s)
                RETURNING id
                """,
                (
                    datos["autor_id"],
                    datos["titulo"],
                    datos.get("contenido"),
                    datos.get("imagen_url"),
                    datos.get("categoria"),
                    datos.get("publicado", False),
                ),
            )
            publicacion = cur.fetchone()
            for rol_id in set(audiencias):
                cur.execute(
                    """
                    INSERT INTO publicacion_audiencias (
                        publicacion_id, rol_objetivo_id
                    )
                    VALUES (%s, %s)
                    ON CONFLICT DO NOTHING
                    """,
                    (publicacion["id"], rol_id),
                )
        conn.commit()
    except Exception:
        conn.rollback()
        log.exception("No se pudo crear la publicacion")
        return None

    creada = obtenerPublicacionPorId(publicacion["id"], conn)
    _notificarPublicacion(creada, conn)
    return creada


def listarPublicaciones(
    conn: Connection,
    publicado: bool | None = None,
    autor_id: UUID | None = None,
    categoria: str | None = None,
    rol_audiencia_id: int | None = None,
) -> list[dict]:
    filtros: list[str] = []
    params: list = []
    if publicado is not None:
        filtros.append("p.publicado = %s")
        params.append(publicado)
    if autor_id:
        filtros.append("p.autor_id = %s")
        params.append(autor_id)
    if categoria:
        filtros.append("p.categoria = %s")
        params.append(categoria)
    if rol_audiencia_id:
        filtros.append(
            "("
            "NOT EXISTS (SELECT 1 FROM publicacion_audiencias pa "
            "WHERE pa.publicacion_id = p.id) "
            "OR EXISTS (SELECT 1 FROM publicacion_audiencias pa "
            "WHERE pa.publicacion_id = p.id AND pa.rol_objetivo_id = %s)"
            ")"
        )
        params.append(rol_audiencia_id)
    where_sql = f"WHERE {' AND '.join(filtros)}" if filtros else ""

    with conn.cursor() as cur:
        cur.execute(
            f"""
            SELECT
                p.id, p.autor_id,
                CONCAT_WS(' ', u.nombre, u.apellido1) AS autor_nombre,
                p.titulo, p.contenido, p.imagen_url, p.categoria,
                p.publicado, p.fecha_creacion, p.fecha_actualizacion
            FROM publicaciones p
            JOIN usuarios u ON u.id = p.autor_id
            {where_sql}
            ORDER BY p.fecha_creacion DESC
            """,
            params,
        )
        filas = cur.fetchall()

    for fila in filas:
        fila["audiencias"] = _cargarAudiencias(fila["id"], conn)
    return filas


def obtenerPublicacionPorId(publicacion_id: UUID, conn: Connection) -> dict | None:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT
                p.id, p.autor_id,
                CONCAT_WS(' ', u.nombre, u.apellido1) AS autor_nombre,
                p.titulo, p.contenido, p.imagen_url, p.categoria,
                p.publicado, p.fecha_creacion, p.fecha_actualizacion
            FROM publicaciones p
            JOIN usuarios u ON u.id = p.autor_id
            WHERE p.id = %s
            """,
            (publicacion_id,),
        )
        fila = cur.fetchone()
    if fila:
        fila["audiencias"] = _cargarAudiencias(publicacion_id, conn)
    return fila


def actualizarPublicacion(
    publicacion_id: UUID,
    datos: dict,
    conn: Connection,
) -> dict | None:
    audiencias = datos.pop("audiencias_ids", None)
    campos = {k: v for k, v in datos.items() if v is not None}

    if not campos and audiencias is None:
        return None

    publicado_antes = None
    if datos.get("publicado") is not None:
        anterior = obtenerPublicacionPorId(publicacion_id, conn)
        publicado_antes = anterior["publicado"] if anterior else None

    try:
        with conn.cursor() as cur:
            if campos:
                set_sql = ", ".join(f"{col} = %s" for col in campos)
                set_sql += ", fecha_actualizacion = CURRENT_TIMESTAMP"
                cur.execute(
                    f"UPDATE publicaciones SET {set_sql} WHERE id = %s RETURNING id",
                    list(campos.values()) + [publicacion_id],
                )
                actualizado = cur.fetchone()
            else:
                cur.execute(
                    """
                    UPDATE publicaciones
                    SET fecha_actualizacion = CURRENT_TIMESTAMP
                    WHERE id = %s
                    RETURNING id
                    """,
                    (publicacion_id,),
                )
                actualizado = cur.fetchone()
            if not actualizado:
                conn.rollback()
                return None

            if audiencias is not None:
                cur.execute(
                    "DELETE FROM publicacion_audiencias WHERE publicacion_id = %s",
                    (publicacion_id,),
                )
                for rol_id in set(audiencias):
                    cur.execute(
                        """
                        INSERT INTO publicacion_audiencias (
                            publicacion_id, rol_objetivo_id
                        )
                        VALUES (%s, %s)
                        ON CONFLICT DO NOTHING
                        """,
                        (publicacion_id, rol_id),
                    )
        conn.commit()
    except Exception:
        conn.rollback()
        log.exception("No se pudo actualizar la publicacion %s", publicacion_id)
        return None

    actualizada = obtenerPublicacionPorId(publicacion_id, conn)
    if (
        actualizada
        and actualizada["publicado"]
        and publicado_antes is False
    ):
        _notificarPublicacion(actualizada, conn)
    return actualizada


def publicarPublicacion(publicacion_id: UUID, publicado: bool, conn: Connection) -> dict | None:
    return actualizarPublicacion(
        publicacion_id,
        {"publicado": publicado},
        conn,
    )


def eliminarPublicacion(publicacion_id: UUID, conn: Connection) -> bool:
    try:
        with conn.cursor() as cur:
            cur.execute(
                "DELETE FROM publicaciones WHERE id = %s RETURNING id",
                (publicacion_id,),
            )
            eliminado = cur.fetchone() is not None
        conn.commit()
        return eliminado
    except Exception:
        conn.rollback()
        return False
