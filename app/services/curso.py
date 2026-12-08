from uuid import UUID

from psycopg import Connection

from app.services.estudiante import (
    obtenerEstudiantePorId,
    validarApoderado,
    validarEstudiante,
)
from app.services.permisos import obtenerCategoriaDeUsuario


COLUMNAS_CURSO = """
    c.id,
    c.categoria,
    c.nivel,
    c.profesor_jefe_id,
    NULLIF(CONCAT_WS(' ', u.nombre, u.apellido1), '') AS profesor_jefe_nombre
"""

CAMPOS_EDITABLES_CURSO = {"categoria", "nivel", "profesor_jefe_id"}


def validarProfesorJefeDocente(cur, profesor_jefe_id: UUID | None) -> str | None:
    """Regla de negocio: el profesor jefe de un curso debe ser docente."""
    if profesor_jefe_id is None:
        return None

    categoria = obtenerCategoriaDeUsuario(cur, profesor_jefe_id)
    if categoria is None:
        return "El usuario indicado como profesor jefe no existe"
    if categoria != "docente":
        return "El profesor jefe debe tener un rol docente"
    return None


def listarCursos(conn: Connection) -> list[dict]:
    with conn.cursor() as cur:
        cur.execute(
            f"""
            SELECT {COLUMNAS_CURSO}
            FROM cursos c
            LEFT JOIN usuarios u ON u.id = c.profesor_jefe_id
            ORDER BY c.categoria, c.nivel, c.id
            """
        )
        return cur.fetchall()


def obtenerCursoPorId(curso_id: int, conn: Connection) -> dict | None:
    with conn.cursor() as cur:
        cur.execute(
            f"""
            SELECT {COLUMNAS_CURSO}
            FROM cursos c
            LEFT JOIN usuarios u ON u.id = c.profesor_jefe_id
            WHERE c.id = %s
            """,
            (curso_id,),
        )
        return cur.fetchone()


def crearCurso(datos: dict, conn: Connection) -> tuple[dict | None, str]:
    try:
        with conn.cursor() as cur:
            error = validarProfesorJefeDocente(
                cur,
                datos.get("profesor_jefe_id"),
            )
            if error:
                conn.rollback()
                return None, error

            cur.execute(
                """
                INSERT INTO cursos (categoria, nivel, profesor_jefe_id)
                VALUES (%s, %s, %s)
                RETURNING id
                """,
                (
                    datos["categoria"],
                    datos["nivel"],
                    datos.get("profesor_jefe_id"),
                ),
            )
            fila = cur.fetchone()
            if not fila:
                conn.rollback()
                return None, "No se pudo crear el curso"
        conn.commit()
    except Exception:
        conn.rollback()
        return None, "No se pudo crear el curso (¿categoría y nivel duplicados?)"

    return obtenerCursoPorId(fila["id"], conn), ""


def actualizarCurso(
    curso_id: int,
    datos: dict,
    conn: Connection,
) -> tuple[dict | None, str]:
    campos = {
        clave: valor
        for clave, valor in datos.items()
        if clave in CAMPOS_EDITABLES_CURSO
    }
    if not campos:
        return None, "No se enviaron cambios para el curso"

    try:
        with conn.cursor() as cur:
            if "profesor_jefe_id" in campos:
                error = validarProfesorJefeDocente(
                    cur,
                    campos["profesor_jefe_id"],
                )
                if error:
                    conn.rollback()
                    return None, error

            set_sql = ", ".join(f"{columna} = %s" for columna in campos)
            cur.execute(
                f"UPDATE cursos SET {set_sql} WHERE id = %s RETURNING id",
                list(campos.values()) + [curso_id],
            )
            actualizado = cur.fetchone()
            if not actualizado:
                conn.rollback()
                return None, "Curso no encontrado"
        conn.commit()
    except Exception:
        conn.rollback()
        return None, "No se pudo actualizar el curso"

    return obtenerCursoPorId(curso_id, conn), ""


def agregarEstudianteCurso(
    curso_id: int,
    datos: dict,
    conn: Connection,
) -> tuple[dict | None, str]:
    """Vincula un estudiante al curso creando o moviendo su fila de detalles."""
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT id FROM cursos WHERE id = %s", (curso_id,))
            if not cur.fetchone():
                conn.rollback()
                return None, "Curso no encontrado"

            error = validarEstudiante(cur, datos["estudiante_id"])
            if error:
                conn.rollback()
                return None, error

            cur.execute(
                """
                SELECT apoderado_id, vinculo_apoderado
                FROM estudiante_detalles
                WHERE id = %s
                """,
                (datos["estudiante_id"],),
            )
            existente = cur.fetchone()

            if existente:
                apoderado_id = datos.get(
                    "apoderado_id",
                    existente["apoderado_id"],
                )
                if "vinculo_apoderado" in datos:
                    vinculo = datos["vinculo_apoderado"]
                else:
                    vinculo = existente["vinculo_apoderado"]
            else:
                apoderado_id = datos.get("apoderado_id")
                vinculo = datos.get("vinculo_apoderado")
                if not apoderado_id:
                    conn.rollback()
                    return (
                        None,
                        "El apoderado es obligatorio para registrar al estudiante",
                    )

            error = validarApoderado(cur, apoderado_id)
            if error:
                conn.rollback()
                return None, error

            cur.execute(
                """
                INSERT INTO estudiante_detalles (
                    id, apoderado_id, vinculo_apoderado, curso_id
                )
                VALUES (%s, %s, %s, %s)
                ON CONFLICT (id) DO UPDATE
                SET apoderado_id = EXCLUDED.apoderado_id,
                    vinculo_apoderado = EXCLUDED.vinculo_apoderado,
                    curso_id = EXCLUDED.curso_id
                RETURNING id
                """,
                (
                    datos["estudiante_id"],
                    apoderado_id,
                    vinculo,
                    curso_id,
                ),
            )
            if not cur.fetchone():
                conn.rollback()
                return None, "No se pudo agregar el estudiante al curso"
        conn.commit()
    except Exception:
        conn.rollback()
        return None, "No se pudo agregar el estudiante al curso"

    return obtenerEstudiantePorId(datos["estudiante_id"], conn), ""


def quitarEstudianteCurso(
    curso_id: int,
    estudiante_id: UUID,
    conn: Connection,
) -> tuple[bool, str]:
    """Elimina la relación académica del estudiante con el curso indicado."""
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                DELETE FROM estudiante_detalles
                WHERE id = %s AND curso_id = %s
                RETURNING id
                """,
                (estudiante_id, curso_id),
            )
            eliminado = cur.fetchone() is not None
        if not eliminado:
            conn.rollback()
            return False, "Estudiante no encontrado en el curso"
        conn.commit()
        return True, ""
    except Exception:
        conn.rollback()
        return False, "No se pudo quitar el estudiante del curso"
