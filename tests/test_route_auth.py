import unittest
from unittest.mock import patch
from uuid import uuid4
from datetime import datetime, timezone

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.database import get_conn
from app.routers import (
    agenda,
    caso,
    cita,
    curso,
    departamento,
    estudiante,
    jefatura,
    notificacion,
    publicacion,
    reporte,
    rol,
    solicitud_agendamiento,
    usuario,
)
from app.services.permisos import get_current_user_context


class ProtectedRoutesAuthTests(unittest.TestCase):
    def setUp(self):
        app = FastAPI()
        for router in (
            agenda.router,
            caso.router,
            cita.router,
            curso.router,
            departamento.router,
            estudiante.router,
            jefatura.router,
            notificacion.router,
            publicacion.router,
            reporte.router,
            rol.router,
            solicitud_agendamiento.router,
            usuario.router,
        ):
            app.include_router(router)
        app.dependency_overrides[get_conn] = lambda: object()
        self.app = app
        self.client = TestClient(app)

    def tearDown(self):
        self.client.close()

    def _crear_usuario(self):
        return self.client.post(
            "/usuarios/crear",
            json={
                "rol_id": 2,
                "departamento_id": 1,
                "nombre": "Estudiante",
                "apellido1": "De Prueba",
                "rut": "11.111.111-1",
                "correo": "estudiante.prueba@liceo.cl",
                "fecha_nacimiento": "2010-05-12",
                "contrasena": "ClavePrueba123",
            },
        )

    def _set_user(self, categoria, **values):
        context = {
            "id": uuid4(),
            "rol_id": 1,
            "departamento_id": 1,
            "categoria": categoria,
        }
        context.update(values)
        self.app.dependency_overrides[get_current_user_context] = lambda: context
        return context

    def test_crear_usuario_requiere_autenticacion(self):
        response = self._crear_usuario()
        self.assertEqual(response.status_code, 401)

    def test_solo_administrador_puede_crear_usuarios(self):
        self._set_user("estudiante")
        response = self._crear_usuario()
        self.assertEqual(response.status_code, 403)

    def test_administrador_puede_crear_usuarios(self):
        usuario_id = uuid4()
        self._set_user("administrador", id=usuario_id)
        salida = {
            "id": usuario_id,
            "rol": "Estudiante",
            "departamento": "Convivencia Escolar",
            "nombre": "Estudiante",
            "apellido1": "De Prueba",
            "apellido2": None,
            "rut": "11.111.111-1",
            "correo": "estudiante.prueba@liceo.cl",
            "fecha_nacimiento": "2010-05-12",
        }
        with patch("app.routers.usuario.crearUsuario", return_value=salida):
            response = self._crear_usuario()
        self.assertEqual(response.status_code, 200)

    def test_rutas_de_gestion_requieren_autenticacion(self):
        paths = (
            "/notificaciones/",
            "/usuarios/",
            "/roles",
            "/departamento/",
            "/publicaciones/",
            "/casos/",
            "/cursos",
            "/estudiantes",
            "/jefatura/estudiantes",
            "/citas/",
            "/solicitudes-agendamiento/",
            "/reportes/",
        )
        for path in paths:
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 401)

    def test_estudiante_no_puede_consultar_casos(self):
        self._set_user("estudiante")
        response = self.client.get("/casos/")
        self.assertEqual(response.status_code, 403)

    def test_solicitudes_siempre_se_filtran_por_usuario_autenticado(self):
        usuario_id = uuid4()
        otro_id = uuid4()
        self._set_user("estudiante", id=usuario_id)
        with patch(
            "app.routers.solicitud_agendamiento.listarSolicitudes",
            return_value=[],
        ) as listar_mock:
            response = self.client.get(
                f"/solicitudes-agendamiento/?solicitante_id={otro_id}"
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(listar_mock.call_args.kwargs["solicitante_id"], usuario_id)

    def test_notificaciones_se_filtran_por_receptor_autenticado(self):
        usuario_id = uuid4()
        self._set_user("estudiante", id=usuario_id)
        with patch(
            "app.routers.notificacion.listarNotificaciones",
            return_value=[],
        ) as listar_mock:
            response = self.client.get(
                f"/notificaciones/?receptor_id={uuid4()}"
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(listar_mock.call_args.kwargs["receptor_id"], usuario_id)

    def test_citas_se_filtran_por_solicitante_autenticado(self):
        usuario_id = uuid4()
        self._set_user("apoderado", id=usuario_id)
        with patch(
            "app.routers.cita.listarCitas",
            return_value=[],
        ) as listar_mock:
            response = self.client.get(
                f"/citas/?solicitante_id={uuid4()}"
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(listar_mock.call_args.kwargs["solicitante_id"], usuario_id)

    def test_reporte_listado_filtra_por_emisor_autenticado(self):
        usuario_id = uuid4()
        self._set_user("estudiante", id=usuario_id)
        with patch(
            "app.routers.reporte.listarReportes",
            return_value=[],
        ) as listar_mock:
            response = self.client.get("/reportes/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(listar_mock.call_args.kwargs["emisor_id"], usuario_id)

    def test_caso_derivado_limita_departamento_y_oculta_datos_confidenciales(self):
        self._set_user("derivado", departamento_id=3)
        caso = {
            "id": 4,
            "folio": "CASO-2026-0004",
            "departamento_id": 3,
            "departamento_nombre": "UTP",
            "encargado_id": uuid4(),
            "encargado_nombre": "Encargado",
            "tipo_caso": "Convivencia",
            "titulo": "Caso confidencial",
            "descripcion": "Detalle confidencial",
            "prioridad": "alta",
            "estado": "En Proceso",
            "fecha_creacion": datetime.now(timezone.utc),
            "participantes": [
                {
                    "usuario_id": uuid4(),
                    "nombre": "Estudiante",
                    "apellido1": "Prueba",
                    "rut": "11.111.111-1",
                    "rol_en_caso": "estudiante",
                }
            ],
        }
        with patch("app.routers.caso.listarCasos", return_value=[caso]) as listar_mock:
            response = self.client.get("/casos/?departamento_id=1")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(listar_mock.call_args.kwargs["departamento_id"], 3)
        data = response.json()[0]
        self.assertEqual(data["titulo"], "Caso derivado")
        self.assertIsNone(data["descripcion"])
        self.assertIsNone(data["encargado_id"])
        self.assertEqual(data["participantes"], [])


if __name__ == "__main__":
    unittest.main()
