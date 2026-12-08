import unittest
from unittest.mock import MagicMock, patch
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.database import get_conn
from app.routers import curso, estudiante
from app.services.curso import agregarEstudianteCurso, quitarEstudianteCurso
from app.services.estudiante import (
    actualizarEstudiante,
    validarApoderado,
    validarEstudiante,
)
from app.services.permisos import get_current_user_context


def _estudiante_salida(estudiante_id, curso_id=1):
    return {
        "estudiante_id": estudiante_id,
        "nombre": "Ana",
        "apellido1": "Pérez",
        "apellido2": None,
        "rut": "11.111.111-1",
        "correo": "ana@liceo.cl",
        "curso_id": curso_id,
        "categoria": "1° Medio",
        "nivel": "A",
        "apoderado_id": uuid4(),
        "apoderado_nombre": "María Pérez",
        "apoderado_correo": "maria@correo.cl",
        "vinculo_apoderado": "madre",
    }


class CursoEstudiantesRouteTests(unittest.TestCase):
    def setUp(self):
        app = FastAPI()
        app.include_router(curso.router)
        app.include_router(estudiante.router)
        app.dependency_overrides[get_conn] = lambda: object()
        app.dependency_overrides[get_current_user_context] = lambda: {
            "id": uuid4(),
            "rol_id": 1,
            "departamento_id": 1,
            "categoria": "administrador",
        }
        self.app = app
        self.client = TestClient(app)

    def tearDown(self):
        self.client.close()

    def test_agregar_estudiante_al_curso(self):
        estudiante_id = uuid4()
        apoderado_id = uuid4()
        salida = _estudiante_salida(estudiante_id)

        with patch(
            "app.routers.curso.agregarEstudianteCurso",
            return_value=(salida, ""),
        ) as agregar_mock:
            response = self.client.post(
                "/cursos/3/estudiantes",
                json={
                    "estudiante_id": str(estudiante_id),
                    "apoderado_id": str(apoderado_id),
                    "vinculo_apoderado": "madre",
                },
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["estudiante_id"], str(estudiante_id))
        args = agregar_mock.call_args.args
        self.assertEqual(args[0], 3)
        self.assertEqual(args[1]["estudiante_id"], estudiante_id)
        self.assertEqual(args[1]["apoderado_id"], apoderado_id)

    def test_quitar_estudiante_inexistente_en_el_curso(self):
        with patch(
            "app.routers.curso.quitarEstudianteCurso",
            return_value=(False, "Estudiante no encontrado en el curso"),
        ):
            response = self.client.delete(
                f"/cursos/3/estudiantes/{uuid4()}"
            )
        self.assertEqual(response.status_code, 404)

    def test_actualizar_apoderado_y_vinculo(self):
        estudiante_id = uuid4()
        apoderado_id = uuid4()
        salida = _estudiante_salida(estudiante_id)

        with patch(
            "app.routers.estudiante.actualizarEstudiante",
            return_value=(salida, ""),
        ) as actualizar_mock:
            response = self.client.patch(
                f"/estudiantes/actualizar/{estudiante_id}",
                json={
                    "apoderado_id": str(apoderado_id),
                    "vinculo_apoderado": "tutor",
                },
            )

        self.assertEqual(response.status_code, 200)
        args = actualizar_mock.call_args.args
        self.assertEqual(args[0], estudiante_id)
        self.assertEqual(args[1]["apoderado_id"], apoderado_id)
        self.assertEqual(args[1]["vinculo_apoderado"], "tutor")

    def test_actualizar_sin_cambios_responde_400(self):
        with patch(
            "app.routers.estudiante.actualizarEstudiante",
            return_value=(None, "No se enviaron cambios para el estudiante"),
        ):
            response = self.client.patch(
                f"/estudiantes/actualizar/{uuid4()}",
                json={},
            )
        self.assertEqual(response.status_code, 400)


class EstudianteServiceTests(unittest.TestCase):
    def _cursor_con_rol(self, rol):
        cur = MagicMock()
        cur.fetchone.return_value = {
            "id": uuid4(),
            "rol": rol,
            "departamento": None,
        }
        return cur

    def test_valida_estudiante_con_rol_correcto(self):
        cur = self._cursor_con_rol("Estudiante")
        self.assertIsNone(validarEstudiante(cur, uuid4()))

    def test_rechaza_usuario_sin_rol_estudiante(self):
        cur = self._cursor_con_rol("Apoderado")
        self.assertEqual(
            validarEstudiante(cur, uuid4()),
            "El usuario indicado debe tener rol estudiante",
        )

    def test_valida_apoderado_con_rol_correcto(self):
        cur = self._cursor_con_rol("Apoderado")
        self.assertIsNone(validarApoderado(cur, uuid4()))

    def test_rechaza_usuario_sin_rol_apoderado(self):
        cur = self._cursor_con_rol("Estudiante")
        self.assertEqual(
            validarApoderado(cur, uuid4()),
            "El usuario indicado como apoderado debe tener rol apoderado",
        )

    def test_no_permite_dejar_apoderado_nulo(self):
        actualizado, error = actualizarEstudiante(
            uuid4(),
            {"apoderado_id": None},
            MagicMock(),
        )
        self.assertIsNone(actualizado)
        self.assertEqual(error, "El apoderado es obligatorio")

    def test_exige_apoderado_al_crear_ficha_del_estudiante(self):
        conn = MagicMock()
        cur = conn.cursor.return_value.__enter__.return_value
        estudiante_id = uuid4()
        cur.fetchone.side_effect = [
            {"id": 3},
            {
                "id": estudiante_id,
                "rol": "Estudiante",
                "departamento": None,
            },
            None,
        ]

        creado, error = agregarEstudianteCurso(
            3,
            {"estudiante_id": estudiante_id},
            conn,
        )

        self.assertIsNone(creado)
        self.assertEqual(
            error,
            "El apoderado es obligatorio para registrar al estudiante",
        )

    def test_quitar_estudiante_filtra_por_curso(self):
        conn = MagicMock()
        cur = conn.cursor.return_value.__enter__.return_value
        cur.fetchone.return_value = {"id": uuid4()}
        estudiante_id = uuid4()

        ok, error = quitarEstudianteCurso(3, estudiante_id, conn)

        self.assertTrue(ok)
        self.assertEqual(error, "")
        consulta, params = cur.execute.call_args.args
        self.assertIn("curso_id = %s", consulta)
        self.assertEqual(params, (estudiante_id, 3))


if __name__ == "__main__":
    unittest.main()
