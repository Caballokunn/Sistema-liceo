import bcrypt


def listarUsuarios(conn, rol_id: int | None = None, departamento_id: int | None = None):
    filtros = []
    params = []

    if rol_id is not None:
        filtros.append("u.rol_id = %s")
        params.append(rol_id)
    if departamento_id is not None:
        filtros.append("u.departamento_id = %s")
        params.append(departamento_id)

    where_sql = f"WHERE {' AND '.join(filtros)}" if filtros else ""

    try:
        return conn.execute(
            f"""
            SELECT
                u.id,
                r.nombre AS rol,
                d.nombre AS departamento,
                u.nombre,
                u.apellido1,
                u.apellido2,
                u.rut,
                u.correo,
                u.fecha_nacimiento
            FROM usuarios u
            JOIN roles r ON r.id = u.rol_id
            LEFT JOIN departamentos d ON d.id = u.departamento_id
            {where_sql}
            ORDER BY u.apellido1, u.nombre, u.id
            """,
            params,
        ).fetchall()
    except Exception:
        return []


def obtenerUsuarioPorId(id: str, conn):
    try:
        row = conn.execute("""SELECT u.id AS id, r.nombre AS rol, d.nombre AS departamento, u.nombre AS nombre, u.apellido1 AS apellido1, u.apellido2 AS apellido2, u.rut AS rut, u.correo AS correo, u.fecha_nacimiento AS fecha_nacimiento
                            FROM usuarios u 
                            JOIN roles r ON u.rol_id = r.id
                            LEFT JOIN departamentos d ON u.departamento_id = d.id
                            WHERE u.id = %s""", (id,)).fetchone()
        return row
    except Exception as e:
        print("Error al obtener usuario por ID:", e)
        return None


def crearUsuario(usuario: dict, conn):
    try:
        password_hash = bcrypt.hashpw(
            usuario["contrasena"].encode("utf-8"),
            bcrypt.gensalt(),
        ).decode("utf-8")
        fila = conn.execute("""INSERT INTO usuarios (nombre, apellido1, apellido2, rut, correo, fecha_nacimiento, rol_id, departamento_id, contrasenia)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                        RETURNING id""",
                        (usuario['nombre'], usuario['apellido1'], usuario['apellido2'], usuario['rut'],
                         usuario['correo'], usuario['fecha_nacimiento'], usuario['rol_id'],
                         usuario['departamento_id'], password_hash)).fetchone()
        conn.commit()
        if not fila:
            return None
        return obtenerUsuarioPorId(fila["id"], conn)
    except Exception as e:
        print("Error al crear usuario:", e)
        conn.rollback()
        return None


def actualizarUsuario(id: str, usuario: dict, conn):
    try:
        password_hash = None
        if usuario.get('contrasena'):
            password_hash = bcrypt.hashpw(
                usuario["contrasena"].encode("utf-8"),
                bcrypt.gensalt(),
            ).decode("utf-8")

        resultado = conn.execute("""UPDATE usuarios
                        SET nombre = COALESCE(%s, nombre),
                        apellido1 = COALESCE(%s, apellido1),
                        apellido2 = COALESCE(%s, apellido2),
                        rut = COALESCE(%s, rut),
                        correo = COALESCE(%s, correo),
                        fecha_nacimiento = COALESCE(%s, fecha_nacimiento),
                        rol_id = COALESCE(%s, rol_id),
                        departamento_id = COALESCE(%s, departamento_id),
                        contrasenia = COALESCE(%s, contrasenia)
                        WHERE id = %s""",
                        (usuario.get('nombre'), usuario.get('apellido1'), usuario.get('apellido2'),
                         usuario.get('rut'), usuario.get('correo'), usuario.get('fecha_nacimiento'),
                         usuario.get('rol_id'), usuario.get('departamento_id'), password_hash, id))
        if resultado.rowcount == 0:
            conn.rollback()
            return None
        conn.commit()
        return obtenerUsuarioPorId(id, conn)
    except Exception:
        conn.rollback()
        return None


def eliminarUsuario(id: str, conn):
    try:
        conn.execute("""DELETE FROM usuarios WHERE id = %s""", (id,))
        conn.commit()
        return True
    except Exception:
        conn.rollback()
        return False