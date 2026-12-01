from datetime import date
from uuid import UUID

from psycopg import Connection

from app.services.cita import COLUMNAS_CITA

DEPARTAMENTO_CONVIVENCIA = "Convivencia Escolar"


def obtenerEncargadoConvivencia(
    usuario_id: UUID,
    conn: Connection,
) -> dict | None:
    """Devuelve el usuario si pertenece a Convivencia Escolar."""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT
                u.id,
                CONCAT_WS(' ', u.nombre, u.apellido1) AS nombre,
                d.nombre AS departamento
            FROM usuarios u
            JOIN departamentos d ON d.id = u.departamento_id
            WHERE u.id = %s
              AND lower(trim(d.nombre)) = lower(%s)
            """,
            (usuario_id, DEPARTAMENTO_CONVIVENCIA),
        )
        return cur.fetchone()


def obtenerAgenda(
    encargado_id: UUID,
    conn: Connection,
    desde: date | None = None,
    hasta: date | None = None,
    estado: str | None = None,
) -> dict | None:
    """Agenda de un encargado perteneciente a Convivencia Escolar.

    Devuelve las citas agrupadas por día y ordenadas por hora. El encargado
    se identifica por su usuario y debe pertenecer al departamento
    'Convivencia Escolar'.
    """
    encargado = obtenerEncargadoConvivencia(encargado_id, conn)
    if not encargado:
        return None

    with conn.cursor() as cur:
        filtros = [
            """(
                s.solicitante_id = %s
                OR EXISTS (
                    SELECT 1
                    FROM cita_participantes cp
                    WHERE cp.cita_id = c.id AND cp.usuario_id = %s
                )
            )""",
            "s.estado <> 'no_publicada'",
        ]
        params = [encargado_id, encargado_id]

        if estado:
            filtros.append("c.estado = %s")
            params.append(estado)
        if desde:
            filtros.append("c.hora_inicio::date >= %s")
            params.append(desde)
        if hasta:
            filtros.append("c.hora_inicio::date <= %s")
            params.append(hasta)

        cur.execute(
            f"""
            SELECT {COLUMNAS_CITA}
            FROM citas c
            JOIN solicitudes_agendamiento s ON s.id = c.solicitud_id
            JOIN usuarios su ON su.id = s.solicitante_id
            WHERE {' AND '.join(filtros)}
            ORDER BY c.hora_inicio ASC, c.id ASC
            """,
            params,
        )
        filas = cur.fetchall()

    dias: dict[date, list[dict]] = {}
    for cita in filas:
        dias.setdefault(cita["hora_inicio"].date(), []).append(cita)

    return {
        "encargado_id": encargado["id"],
        "encargado_nombre": encargado["nombre"],
        "departamento": encargado["departamento"],
        "desde": desde,
        "hasta": hasta,
        "total": len(filas),
        "dias": [
            {"fecha": fecha, "total": len(citas), "citas": citas}
            for fecha, citas in sorted(dias.items())
        ],
    }
