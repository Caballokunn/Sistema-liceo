import argparse
import os
from getpass import getpass
from pathlib import Path

import bcrypt
import psycopg
from dotenv import load_dotenv
from psycopg.rows import dict_row


def crear_cuenta_admin(
    conn,
    nombre: str,
    apellido1: str,
    rut: str,
    correo: str,
    password_hash: str,
):
    rol = conn.execute(
        """
        SELECT id
        FROM roles
        WHERE lower(btrim(nombre)) IN (
            'admin', 'administrador', 'administrador ti'
        )
        ORDER BY CASE lower(btrim(nombre))
            WHEN 'administrador' THEN 0
            WHEN 'admin' THEN 1
            ELSE 2
        END
        LIMIT 1
        """
    ).fetchone()
    if rol is None:
        rol = conn.execute(
            """
            INSERT INTO roles (nombre)
            VALUES ('Administrador')
            ON CONFLICT (nombre) DO UPDATE SET nombre = EXCLUDED.nombre
            RETURNING id
            """
        ).fetchone()

    departamento = conn.execute(
        """
        INSERT INTO departamentos (nombre)
        VALUES ('Convivencia Escolar')
        ON CONFLICT (nombre) DO UPDATE SET nombre = EXCLUDED.nombre
        RETURNING id
        """
    ).fetchone()
    usuario = conn.execute(
        """
        INSERT INTO usuarios (
            rol_id, departamento_id, nombre, apellido1, rut, correo,
            contrasenia
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        RETURNING id
        """,
        (
            rol["id"],
            departamento["id"],
            nombre,
            apellido1,
            rut,
            correo,
            password_hash,
        ),
    ).fetchone()
    return usuario["id"]


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Crea una cuenta Administradora directamente en PostgreSQL."
    )
    parser.add_argument(
        "--confirm",
        action="store_true",
        help="confirma la creación en la base indicada por DB_URL",
    )
    args = parser.parse_args()
    if not args.confirm:
        parser.error("revisa DB_URL y vuelve a ejecutar con --confirm")

    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    db_url = os.environ.get("DB_URL")
    if not db_url:
        raise SystemExit("Falta configurar DB_URL en el archivo .env")

    nombre = input("Nombre: ").strip()
    apellido1 = input("Primer apellido: ").strip()
    rut = input("RUT: ").strip()
    correo = input("Correo: ").strip()
    contrasena = getpass("Contraseña (8 a 72 bytes): ")
    confirmacion = getpass("Repite la contraseña: ")

    if not all((nombre, apellido1, rut, correo)):
        raise SystemExit("Nombre, apellido, RUT y correo son obligatorios.")
    if contrasena != confirmacion:
        raise SystemExit("Las contraseñas no coinciden.")
    if not 8 <= len(contrasena.encode("utf-8")) <= 72:
        raise SystemExit("La contraseña debe tener entre 8 y 72 bytes.")

    password_hash = bcrypt.hashpw(
        contrasena.encode("utf-8"),
        bcrypt.gensalt(),
    ).decode("utf-8")

    with psycopg.connect(db_url, row_factory=dict_row) as conn:
        with conn.transaction():
            conn.execute("SELECT pg_advisory_xact_lock(731947204)")
            usuario_id = crear_cuenta_admin(
                conn,
                nombre,
                apellido1,
                rut,
                correo,
                password_hash,
            )

    print(f"Cuenta Administradora creada. ID: {usuario_id}")
    print("Inicia sesión en POST /auth/login para obtener tu token.")


if __name__ == "__main__":
    main()
