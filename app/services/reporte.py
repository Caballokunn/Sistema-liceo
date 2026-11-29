from psycopg import Connection


def listarReportes(conn: Connection, estado: str | None = None) -> list[dict]:
    filtros = []
    params = []

    if estado:
        filtros.append("estado = %s")
        params.append(estado)

    where_sql = f"WHERE {' AND '.join(filtros)}" if filtros else ""

    with conn.cursor() as cur:
        cur.execute(
            f"""
            SELECT id, tipo, emisor_id AS emisor, gravedad, descripcion, estado, fecha_creacion
            FROM reportes
            {where_sql}
            ORDER BY fecha_creacion DESC, id DESC
            """,
            params,
        )
        return cur.fetchall()


def obtenerReportePorId(reporte_id: int, conn: Connection) -> dict | None:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT id, tipo, emisor_id AS emisor, gravedad, descripcion, estado, fecha_creacion
            FROM reportes
            WHERE id = %s
            """,
            (reporte_id,),
        )
        return cur.fetchone()


def crearReporte(datos: dict, conn: Connection) -> dict | None:
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO reportes (tipo, emisor_id, gravedad, descripcion, estado)
                VALUES (%s, %s, %s, %s, 'Nuevo')
                RETURNING id
                """,
                (
                    datos["tipo"],
                    datos.get("emisor"),
                    datos["gravedad"],
                    datos.get("descripcion"),
                ),
            )
            reporte = cur.fetchone()
        conn.commit()
        return obtenerReportePorId(reporte["id"], conn) if reporte else None
    except Exception:
        conn.rollback()
        return None


def actualizarReporte(reporte_id: int, datos: dict, conn: Connection) -> bool:
    campos = {k: v for k, v in datos.items() if v is not None}
    if not campos:
        return False

    columnas = {"emisor": "emisor_id"}
    set_sql = ", ".join(f"{columnas.get(col, col)} = %s" for col in campos)
    valores = list(campos.values()) + [reporte_id]

    try:
        with conn.cursor() as cur:
            cur.execute(
                f"UPDATE reportes SET {set_sql} WHERE id = %s RETURNING id",
                valores,
            )
            actualizado = cur.fetchone() is not None
        conn.commit()
        return actualizado
    except Exception:
        conn.rollback()
        return False


def eliminarReporte(reporte_id: int, conn: Connection) -> bool:
    try:
        with conn.cursor() as cur:
            cur.execute(
                "DELETE FROM reportes WHERE id = %s RETURNING id",
                (reporte_id,),
            )
            eliminado = cur.fetchone() is not None
        conn.commit()
        return eliminado
    except Exception:
        conn.rollback()
        return False
