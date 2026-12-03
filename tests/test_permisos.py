import unittest
from uuid import uuid4
from unittest.mock import MagicMock

from fastapi import HTTPException

from app.services.permisos import (
    clasificarUsuario,
    requiere_propietario_o_personal,
)
from scripts.crear_admin_inicial import crear_cuenta_admin


class ClasificarUsuarioTests(unittest.TestCase):
    def test_clasifica_roles(self):
        casos = [
            ({"rol": "Administrador"}, "administrador"),
            ({"rol": "Apoderado"}, "apoderado"),
            ({"rol": "Estudiante"}, "estudiante"),
            ({"rol": "Profesor / Docente"}, "docente"),
            ({"rol": "Equipo Convivencia"}, "convivencia"),
            (
                {"rol": "Personal Derivado", "departamento": "UTP"},
                "derivado",
            ),
        ]
        for usuario, esperado in casos:
            with self.subTest(rol=usuario["rol"]):
                self.assertEqual(clasificarUsuario(usuario), esperado)

    def test_normaliza_acentos_y_departamentos(self):
        self.assertEqual(
            clasificarUsuario({"rol": "Profesional", "departamento": "Orientación"}),
            "derivado",
        )
        self.assertEqual(
            clasificarUsuario(
                {"rol": "Profesional", "departamento": "Convivencia Escolar"}
            ),
            "convivencia",
        )

    def test_rol_desconocido_no_recibe_permisos(self):
        self.assertEqual(clasificarUsuario({"rol": "Invitado"}), "desconocido")


class PropietarioTests(unittest.TestCase):
    def test_permite_al_propietario_y_oculta_registros_ajenos(self):
        propio = uuid4()
        usuario = {"id": propio, "categoria": "estudiante"}
        requiere_propietario_o_personal(usuario, propio)
        with self.assertRaises(HTTPException) as error:
            requiere_propietario_o_personal(usuario, uuid4())
        self.assertEqual(error.exception.status_code, 404)

    def test_personal_configurado_puede_acceder(self):
        usuario = {"id": uuid4(), "categoria": "convivencia"}
        requiere_propietario_o_personal(
            usuario,
            uuid4(),
            personal=("convivencia",),
        )


class CrearAdministradorTests(unittest.TestCase):
    def test_crea_otra_cuenta_aunque_ya_exista_un_rol_administrador(self):
        conn = MagicMock()
        conn.execute.return_value.fetchone.side_effect = [
            {"id": 1},
            {"id": 2},
            {"id": uuid4()},
        ]

        usuario_id = crear_cuenta_admin(
            conn,
            "Diego",
            "Prueba",
            "11.111.111-1",
            "diego.prueba@liceo.cl",
            "hash-de-prueba",
        )

        self.assertIsNotNone(usuario_id)
        consulta_usuario = conn.execute.call_args_list[-1]
        self.assertIn("INSERT INTO usuarios", consulta_usuario.args[0])


if __name__ == "__main__":
    unittest.main()
