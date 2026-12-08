import unittest
from datetime import datetime, timezone
from unittest.mock import patch
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.database import get_conn
from app.routers import publicacion
from app.schemas.publicacion import CrearPublicacionIn
from app.services.permisos import get_current_user_context


def _publicacion_salida(autor_id, publicado=True, audiencias=None):
    return {
        "id": uuid4(),
        "autor_id": autor_id,
        "autor_nombre": "Encargado Convivencia",
        "titulo": "Aviso general",
        "contenido": "Contenido de prueba",
        "imagen_url": None,
        "categoria": "General",
        "publicado": publicado,
        "fecha_creacion": datetime.now(timezone.utc),
        "fecha_actualizacion": None,
        "audiencias": audiencias or [],
    }


class CrearPublicacionSchemaTests(unittest.TestCase):
    def test_autor_id_no_se_exige_en_el_body(self):
        datos = CrearPublicacionIn(
            titulo="Aviso",
            contenido="Contenido",
            audiencias_ids=[2],
        )
        self.assertEqual(datos.titulo, "Aviso")
        self.assertEqual(datos.audiencias_ids, [2])


class PublicacionRouteTests(unittest.TestCase):
    def setUp(self):
        app = FastAPI()
        app.include_router(publicacion.router)
        app.dependency_overrides[get_conn] = lambda: object()
        self.app = app

    def tearDown(self):
        if hasattr(self, "client"):
            self.client.close()

    def _set_user(self, categoria, rol_id=3):
        context = {
            "id": uuid4(),
            "rol_id": rol_id,
            "departamento_id": 1,
            "categoria": categoria,
        }
        self.app.dependency_overrides[get_current_user_context] = lambda: context
        self.client = TestClient(self.app)
        return context

    def test_crear_publicacion_toma_autor_id_del_token(self):
        usuario = self._set_user("convivencia")
        salida = _publicacion_salida(usuario["id"])

        with patch(
            "app.routers.publicacion.crearPublicacion",
            return_value=salida,
        ) as crear_mock:
            response = self.client.post(
                "/publicaciones/crear",
                json={
                    "titulo": "Aviso general",
                    "contenido": "Contenido de prueba",
                    "publicado": True,
                    "audiencias_ids": [2],
                },
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(crear_mock.call_args.args[0]["autor_id"], usuario["id"])

    def test_administrador_puede_crear_publicaciones(self):
        usuario = self._set_user("administrador")
        salida = _publicacion_salida(usuario["id"])

        with patch(
            "app.routers.publicacion.crearPublicacion",
            return_value=salida,
        ) as crear_mock:
            response = self.client.post(
                "/publicaciones/crear",
                json={"titulo": "Aviso administrativo", "publicado": True},
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(crear_mock.call_args.args[0]["autor_id"], usuario["id"])

    def test_administrador_puede_listar_todas_las_publicaciones(self):
        self._set_user("administrador")
        autor_id = uuid4()
        with patch(
            "app.routers.publicacion.listarPublicaciones",
            return_value=[],
        ) as listar_mock:
            response = self.client.get(
                f"/publicaciones/?publicado=false&rol_audiencia_id=99&autor_id={autor_id}"
            )

        self.assertEqual(response.status_code, 200)
        kwargs = listar_mock.call_args.kwargs
        self.assertFalse(kwargs["publicado"])
        self.assertEqual(kwargs["rol_audiencia_id"], 99)
        self.assertEqual(kwargs["autor_id"], autor_id)

    def test_administrador_puede_ver_borradores_de_cualquier_audiencia(self):
        self._set_user("administrador")
        autor_id = uuid4()
        with patch(
            "app.routers.publicacion.obtenerPublicacionPorId",
            return_value=_publicacion_salida(
                autor_id,
                publicado=False,
                audiencias=[{"id": 4, "nombre": "Apoderado"}],
            ),
        ):
            response = self.client.get(f"/publicaciones/{uuid4()}")

        self.assertEqual(response.status_code, 200)

    def test_estudiante_no_puede_crear_publicaciones(self):
        self._set_user("estudiante", rol_id=2)
        response = self.client.post(
            "/publicaciones/crear",
            json={"titulo": "Aviso"},
        )
        self.assertEqual(response.status_code, 403)

    def test_otros_roles_solo_listan_publicadas_y_de_su_audiencia(self):
        usuario = self._set_user("estudiante", rol_id=2)
        with patch(
            "app.routers.publicacion.listarPublicaciones",
            return_value=[],
        ) as listar_mock:
            response = self.client.get(
                "/publicaciones/?publicado=false&rol_audiencia_id=99&autor_id="
                f"{uuid4()}"
            )

        self.assertEqual(response.status_code, 200)
        kwargs = listar_mock.call_args.kwargs
        self.assertTrue(kwargs["publicado"])
        self.assertEqual(kwargs["rol_audiencia_id"], usuario["rol_id"])
        self.assertIsNone(kwargs["autor_id"])

    def test_publicacion_no_publicada_se_oculta_a_otros_roles(self):
        self._set_user("estudiante", rol_id=2)
        autor_id = uuid4()
        with patch(
            "app.routers.publicacion.obtenerPublicacionPorId",
            return_value=_publicacion_salida(autor_id, publicado=False),
        ):
            response = self.client.get(f"/publicaciones/{uuid4()}")
        self.assertEqual(response.status_code, 404)

    def test_publicacion_de_otra_audiencia_se_oculta(self):
        self._set_user("estudiante", rol_id=2)
        autor_id = uuid4()
        with patch(
            "app.routers.publicacion.obtenerPublicacionPorId",
            return_value=_publicacion_salida(
                autor_id,
                publicado=True,
                audiencias=[{"id": 4, "nombre": "Apoderado"}],
            ),
        ):
            response = self.client.get(f"/publicaciones/{uuid4()}")
        self.assertEqual(response.status_code, 404)


if __name__ == "__main__":
    unittest.main()
