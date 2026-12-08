from uuid import UUID

from psycopg import Connection

from app.services.permisos import obtenerCategoriaDeUsuario


COLUMNAS_ESTUDIANTE = """
    ed.id AS estudiante_id,
    u.nombre,
    u.apellido1,
    u.apellido2,
    u.rut,
    u.correo,
    ed.curso_id,
    c.categoria,
    c.nivel,
    ed.apoderado_id,
    NULLIF(CONCAT_WS(' ', a.nombre, a.apellido1), '') AS apoderado_nombre,
    a.correo AS apoderado_correo,
    ed.vinculo_apoderado
"""

CAMPOS_EDITABLES_ESTUDIANTE = {"apoderado_id", "vinculo_apoderado"}


def listarEstudiantes(
    conn: Connection,
    curso_id: int | None = None,
) -> list[dict]:
    filtro = "WHERE ed.curso_id = %s" if curso_id is not None else ""
    params = (curso_id,) if curso_id is not None else ()
    with conn.cursor() as cur:
        cur.execute(
            f"""
            SELECT {COLUMNAS_ESTUDIANTE}
            FROM estudiante_detalles ed
            JOIN usuarios u ON u.id = ed.id
            JOIN cursos c ON c.id = ed.curso_id
            JOIN usuarios a ON a.id = ed.apoderado_id
            {filtro}
            ORDER BY c.categoria, c.nivel, u.apellido1, u.nombre, u.id
            """,
            params,
        )
        return cur.fetchall()


def obtenerEstudiantePorId(
    estudiante_id: UUID,
    conn: Connection,
) -> dict | None:
    with conn.cursor() as cur:
        cur.execute(
            f"""
            SELECT {COLUMNAS_ESTUDIANTE}
            FROM estudiante_detalles ed
            JOIN usuarios u ON u.id = ed.id
            JOIN cursos c ON c.id = ed.curso_id
            JOIN usuarios a ON a.id = ed.apoderado_id
            WHERE ed.id = %s
            """,
            (estudiante_id,),
        )
        return cur.fetchone()


def validarEstudiante(cur, estudiante_id: UUID) -> str | None:
    categoria = obtenerCategoriaDeUsuario(cur, estudiante_id)
    if categoria is None:
        return "El estudiante indicado no existe"
    if categoria != "estudiante":
        return "El usuario indicado debe tener rol estudiante"
    return None


def validarApoderado(cur, apoderado_id: UUID) -> str | None:
    categoria = obtenerCategoriaDeUsuario(cur, apoderado_id)
    if categoria is None:
        return "El apoderado indicado no existe"
    if categoria != "apoderado":
        return "El usuario indicado como apoderado debe tener rol apoderado"
    return None


def actualizarEstudiante(
    estudiante_id: UUID,
    datos: dict,
    conn: Connection,
) -> tuple[dict | None, str]:
    campos = {
        clave: valor
        for clave, valor in datos.items()
        if clave in CAMPOS_EDITABLES_ESTUDIANTE
    }
    if not campos:
        return None, "No se enviaron cambios para el estudiante"
    if "apoderado_id" in campos and campos["apoderado_id"] is None:
        return None, "El apoderado es obligatorio"

    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id FROM estudiante_detalles WHERE id = %s",
                (estudiante_id,),
            )
            if not cur.fetchone():
                conn.rollback()
                return None, "Estudiante no encontrado"

            if "apoderado_id" in campos:
                error = validarApoderado(cur, campos["apoderado_id"])
                if error:
                    conn.rollback()
                    return None, error

            set_sql = ", ".join(f"{columna} = %s" for columna in campos)
            cur.execute(
                f"UPDATE estudiante_detalles SET {set_sql} WHERE id = %s",
                list(campos.values()) + [estudiante_id],
            )
        conn.commit()
    except Exception:
        conn.rollback()
        return None, "No se pudo actualizar el estudiante"

    return obtenerEstudiantePorId(estudiante_id, conn), ""
