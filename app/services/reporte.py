import logging
import os
from uuid import UUID

from psycopg import Connection

log = logging.getLogger("reporte")

GRAVEDADES_REPORTE = ["baja", "media", "alta", "critica"]
GRAVEDADES_REPORTE_DESC = list(reversed(GRAVEDADES_REPORTE))
NIVELES_CHAT = ["no_aplica", "leve", "grave", "gravisima"]
MAPA_GRAVEDAD = {
    "leve": "baja",
    "grave": "alta",
    "gravisima": "critica",
}

COLUMNAS_REPORTE = (
    "id, tipo, emisor_id AS emisor, gravedad, descripcion, estado, "
    "consulta_id, fecha_evaluacion, fecha_creacion"
)


def mapearGravedad(nivel: str) -> str | None:
    """Convierte la gravedad del chat al nivel usado por los reportes."""
    return MAPA_GRAVEDAD.get((nivel or "").strip().lower())


def requiereReporte(nivel: str) -> bool:
    """Indica si la gravedad estimada alcanza el mínimo para generar un reporte.

    El umbral se puede ajustar con REPORTE_GRAVEDAD_MINIMA (por defecto "grave").
    """
    
    minimo = "grave"
    actual = (nivel or "").strip().lower()
    if actual not in NIVELES_CHAT:
        return False
    return NIVELES_CHAT.index(actual) >= NIVELES_CHAT.index(minimo)


def _mayorGravedad(a: str | None, b: str | None) -> str | None:
    if a not in GRAVEDADES_REPORTE:
        return b
    if b not in GRAVEDADES_REPORTE:
        return a
    return a if GRAVEDADES_REPORTE.index(a) >= GRAVEDADES_REPORTE.index(b) else b


def _construirDescripcion(
    mensaje: str,
    respuesta: str,
    perfil: str,
    gravedad_chat: str,
    temas: list[str] | None = None,
) -> str:
    lineas = [
        "Reporte generado automáticamente por el asistente virtual.",
        f"Gravedad estimada: {gravedad_chat}.",
        f"Perfil del consultante: {perfil}.",
    ]
    if temas:
        lineas.append("Temas detectados: " + ", ".join(temas) + ".")
    lineas.extend(["", "Mensaje del usuario:", mensaje.strip()[:2000]])
    if respuesta:
        lineas.extend(["", "Respuesta entregada:", respuesta.strip()[:2000]])
    return "\n".join(lineas)


def registrarReporteDesdeConsulta(
    consulta_id: UUID,
    emisor_id: UUID | None,
    gravedad_chat: str,
    mensaje: str,
    respuesta: str,
    perfil: str,
    conn: Connection,
    temas: list[str] | None = None,
) -> tuple[dict | None, bool]:
    """Crea o actualiza el reporte interno asociado a una consulta del chat.

    Devuelve (reporte, creado). Si la gravedad no alcanza el umbral, devuelve
    (None, False). Los errores se registran y no interrumpen la conversación.
    """
    if not requiereReporte(gravedad_chat):
        return None, False

    gravedad = mapearGravedad(gravedad_chat)
    if not gravedad:
        return None, False

    descripcion = _construirDescripcion(mensaje, respuesta, perfil, gravedad_chat, temas)

    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, gravedad FROM reportes WHERE consulta_id = %s",
                (consulta_id,),
            )
            existente = cur.fetchone()

            if existente:
                nueva_gravedad = _mayorGravedad(existente["gravedad"], gravedad)
                cur.execute(
                    f"""
                    UPDATE reportes
                    SET gravedad = %s, descripcion = %s
                    WHERE id = %s
                    RETURNING {COLUMNAS_REPORTE}
                    """,
                    (nueva_gravedad, descripcion, existente["id"]),
                )
                creado = False
            else:
                cur.execute(
                    f"""
                    INSERT INTO reportes (tipo, emisor_id, gravedad, descripcion, estado, consulta_id)
                    VALUES ('alerta', %s, %s, %s, 'Nuevo', %s)
                    RETURNING {COLUMNAS_REPORTE}
                    """,
                    (emisor_id, gravedad, descripcion, consulta_id),
                )
                creado = True

            reporte = cur.fetchone()
        conn.commit()
        return reporte, creado
    except Exception:
        conn.rollback()
        log.exception("No se pudo registrar el reporte de la consulta %s", consulta_id)
        return None, False


def listarReportes(
    conn: Connection,
    estado: str | None = None,
    gravedad: str | None = None,
    emisor_id: UUID | None = None,
) -> list[dict]:
    filtros = []
    params = []

    if estado:
        filtros.append("estado = %s")
        params.append(estado)
    if gravedad:
        filtros.append("gravedad = %s")
        params.append(gravedad)
    if emisor_id:
        filtros.append("emisor_id = %s")
        params.append(emisor_id)

    where_sql = f"WHERE {' AND '.join(filtros)}" if filtros else ""

    with conn.cursor() as cur:
        cur.execute(
            f"""
            SELECT {COLUMNAS_REPORTE}
            FROM reportes
            {where_sql}
            ORDER BY fecha_creacion DESC, id DESC
            """,
            params,
        )
        return cur.fetchall()


def listarReportesPorGravedad(
    conn: Connection,
    estado: str | None = None,
    emisor_id: UUID | None = None,
) -> list[dict]:
    """Agrupa los reportes de mayor a menor gravedad (crítica, alta, media, baja)."""
    reportes = listarReportes(conn, estado=estado, emisor_id=emisor_id)
    grupos = {g: [] for g in GRAVEDADES_REPORTE_DESC}
    for r in reportes:
        if r.get("gravedad") in grupos:
            grupos[r["gravedad"]].append(r)

    return [
        {"gravedad": g, "total": len(grupos[g]), "reportes": grupos[g]}
        for g in GRAVEDADES_REPORTE_DESC
    ]


def obtenerReportePorId(reporte_id: int, conn: Connection) -> dict | None:
    with conn.cursor() as cur:
        cur.execute(
            f"""
            SELECT {COLUMNAS_REPORTE}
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
                f"""
                INSERT INTO reportes (tipo, emisor_id, gravedad, descripcion, estado, consulta_id)
                VALUES (%s, %s, %s, %s, %s, %s)
                RETURNING {COLUMNAS_REPORTE}
                """,
                (
                    datos["tipo"],
                    datos.get("emisor"),
                    datos["gravedad"],
                    datos.get("descripcion"),
                    datos.get("estado") or "Nuevo",
                    datos.get("consulta_id"),
                ),
            )
            reporte = cur.fetchone()
        conn.commit()
        return reporte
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


def evaluarReporte(
    reporte_id: int,
    datos: dict,
    conn: Connection,
) -> dict | None:
    campos = [
        "estado = %s",
        "fecha_evaluacion = CURRENT_TIMESTAMP",
    ]
    valores: list = [datos.get("estado") or "Evaluado"]

    if datos.get("gravedad"):
        campos.append("gravedad = %s")
        valores.append(datos["gravedad"])

    valores.append(reporte_id)

    try:
        with conn.cursor() as cur:
            cur.execute(
                f"UPDATE reportes SET {', '.join(campos)} WHERE id = %s RETURNING id",
                valores,
            )
            actualizado = cur.fetchone() is not None
        conn.commit()
        return obtenerReportePorId(reporte_id, conn) if actualizado else None
    except Exception:
        conn.rollback()
        return None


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
