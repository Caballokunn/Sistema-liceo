import unittest
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.database import get_conn
from app.routers import jefatura
from app.services.curso import validarProfesorJefeDocente
from app.services.permisos import get_current_user_context


class JefaturaRouteTests(unittest.TestCase):
    def setUp(self):
        app = FastAPI()
        app.include_router(jefatura.router)
        app.dependency_overrides[get_conn] = lambda: object()
        self.app = app
        self.client = TestClient(app)

    def tearDown(self):
        self.client.close()

    def _set_user(self, categoria):
        context = {
            "id": uuid4(),
            "rol_id": 1,
            "departamento_id": None,
            "categoria": categoria,
        }
        self.app.dependency_overrides[get_current_user_context] = lambda: context
        return context

    def test_solo_docentes_consultan_la_jefatura(self):
        self._set_user("estudiante")
        response = self.client.get("/jefatura/estudiantes")
        self.assertEqual(response.status_code, 403)

    def test_estudiante_de_otro_curso_se_oculta_con_404(self):
        self._set_user("docente")
        with patch(
            "app.routers.jefatura.esEstudianteDeJefatura",
            return_value=False,
        ):
            response = self.client.get(
                f"/jefatura/estudiantes/{uuid4()}/casos"
            )
        self.assertEqual(response.status_code, 404)

    def test_trazabilidad_excluye_datos_confidenciales(self):
        self._set_user("docente")
        casos = [
            {
                "caso_id": 4,
                "folio": "CASO-2026-0004",
                "resumen": "Conflicto entre estudiantes",
                "tipo_caso": "Convivencia",
                "prioridad": "alta",
                "departamento_nombre": "Convivencia Escolar",
                "estado": "En Proceso",
                "fecha_creacion": datetime.now(timezone.utc),
            }
        ]
        with patch(
            "app.routers.jefatura.esEstudianteDeJefatura",
            return_value=True,
        ), patch(
            "app.routers.jefatura.obtenerTrazabilidadEstudiante",
            return_value=casos,
        ):
            response = self.client.get(
                f"/jefatura/estudiantes/{uuid4()}/casos"
            )

        self.assertEqual(response.status_code, 200)
        data = response.json()[0]
        self.assertEqual(data["departamento_nombre"], "Convivencia Escolar")
        self.assertEqual(data["estado"], "En Proceso")
        self.assertEqual(
            set(data),
            {
                "caso_id",
                "folio",
                "resumen",
                "tipo_caso",
                "prioridad",
                "departamento_nombre",
                "estado",
                "fecha_creacion",
            },
        )
        for campo in (
            "descripcion",
            "participantes",
            "rut",
            "ficha_clinica",
            "notas_psicosociales",
            "detalles_medicos",
        ):
            self.assertNotIn(campo, data)


class ValidarProfesorJefeTests(unittest.TestCase):
    def _cursor_con_rol(self, rol):
        cur = MagicMock()
        cur.fetchone.return_value = {
            "id": uuid4(),
            "rol": rol,
            "departamento": None,
        }
        return cur

    def test_acepta_docente_como_profesor_jefe(self):
        cur = self._cursor_con_rol("Profesor Jefe")
        self.assertIsNone(validarProfesorJefeDocente(cur, uuid4()))

    def test_rechaza_usuario_no_docente(self):
        cur = self._cursor_con_rol("Apoderado")
        self.assertEqual(
            validarProfesorJefeDocente(cur, uuid4()),
            "El profesor jefe debe tener un rol docente",
        )

    def test_permite_dejar_curso_sin_profesor_jefe(self):
        cur = MagicMock()
        self.assertIsNone(validarProfesorJefeDocente(cur, None))


if __name__ == "__main__":
    unittest.main()
