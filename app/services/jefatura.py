from uuid import UUID

from psycopg import Connection

from app.services.caso import formatearFolio


def listarEstudiantesJefatura(
    profesor_jefe_id: UUID,
    conn: Connection,
) -> list[dict]:
    """Lista los estudiantes de los cursos donde el usuario es profesor jefe."""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT ed.id AS estudiante_id,
                   u.nombre,
                   u.apellido1,
                   u.rut,
                   c.id AS curso_id,
                   c.categoria,
                   c.nivel
            FROM cursos c
            JOIN estudiante_detalles ed ON ed.curso_id = c.id
            JOIN usuarios u ON u.id = ed.id
            WHERE c.profesor_jefe_id = %s
            ORDER BY c.categoria, c.nivel, u.apellido1, u.nombre, u.id
            """,
            (profesor_jefe_id,),
        )
        return cur.fetchall()


def esEstudianteDeJefatura(
    estudiante_id: UUID,
    profesor_jefe_id: UUID,
    conn: Connection,
) -> bool:
    """Indica si el estudiante pertenece a un curso del profesor jefe."""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT 1
            FROM estudiante_detalles ed
            JOIN cursos c ON c.id = ed.curso_id
            WHERE ed.id = %s
              AND c.profesor_jefe_id = %s
            """,
            (estudiante_id, profesor_jefe_id),
        )
        return cur.fetchone() is not None


def obtenerTrazabilidadEstudiante(
    estudiante_id: UUID,
    conn: Connection,
) -> list[dict]:
    """Casos en los que participa el estudiante, en formato de trazabilidad.

    Solo se seleccionan columnas explícitas y seguras para el profesor jefe.
    Nunca se incluyen descripción, participantes, RUT, adjuntos ni datos de
    fichas clínicas, notas psicosociales o antecedentes médicos.
    """
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT c.id AS caso_id,
                   c.titulo AS resumen,
                   c.tipo_caso,
                   c.prioridad,
                   d.nombre AS departamento_nombre,
                   c.estado,
                   c.fecha_creacion
            FROM casos c
            JOIN caso_participantes cp ON cp.caso_id = c.id
            LEFT JOIN departamentos d ON d.id = c.departamento_id
            WHERE cp.usuario_id = %s
            ORDER BY c.fecha_creacion DESC, c.id DESC
            """,
            (estudiante_id,),
        )
        casos = cur.fetchall()

    for caso in casos:
        caso["folio"] = formatearFolio(caso["caso_id"], caso["fecha_creacion"])
    return casos
