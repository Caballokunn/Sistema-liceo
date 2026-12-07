import logging
import time
from itertools import zip_longest
from uuid import UUID

import app.database as db
import app.services.llm as llm
import app.services.reporte as reporte_svc
import app.services.seguridad as seguridad
from app.services.embeddings import embed_queries
from app.schemas.consulta import MensajeOut, Fuente

log = logging.getLogger("consulta")


class LLMNoDisponible(RuntimeError):
    """Ningún backend del LLM pudo generar una respuesta."""


class ConsultaNoEncontrada(LookupError):
    """La consulta no existe o no pertenece al usuario."""


# Cantidad de turnos previos que se envían al modelo como contexto de la conversación.
MAX_HISTORIAL = 3


def _articulosDelTema(det, historial: list[dict] | None) -> list[int]:
    """Artículos del protocolo; si el mensaje es un seguimiento, hereda los del tema anterior.

    Solo afecta la búsqueda: la gravedad mínima y el aviso se calculan con el mensaje actual.
    """
    if det.articulos:
        return det.articulos[:2]
    for turno in reversed(historial or []):
        previos = seguridad.detectar(turno["mensaje"] or "").articulos
        if previos:
            return previos[:2]
    return []


def _buscarContexto(pregunta: str, historial: list[dict] | None, k: int,
                    version: str | None) -> list[dict]:
    """Busca con la pregunta sola y, si hay historial, también junto a los mensajes anteriores.

    Así "¿y qué sanción tiene eso?" encuentra los artículos del tema que se venía hablando.
    """
    textos = [pregunta]
    previos = [t["mensaje"][:300] for t in (historial or [])[-2:] if t.get("mensaje")]
    if previos:
        textos.append("\n".join(previos + [pregunta]))

    resultados = [db.buscar(t, v, k, version) for t, v in zip(textos, embed_queries(textos))]

    # Intercala ambas listas sin repetir, para cubrir seguimientos y cambios de tema.
    unicos: dict[int, dict] = {}
    for grupo in zip_longest(*resultados):
        for c in grupo:
            if c is not None:
                unicos.setdefault(c["id"], c)
    return list(unicos.values())[:k]


def enviarMensaje(pregunta: str, perfil: str = "estudiante", version: str | None = None,
              k: int = 6, historial: list[dict] | None = None) -> MensajeOut:
    det = seguridad.detectar(pregunta)

    # Artículo 30° (criterios de gravedad) y protocolo del tema detectado: se fuerzan, no dependen de la búsqueda.
    inicio = time.perf_counter()
    criterios = [{**c, "completo": True}
                 for c in db.buscar_articulos([30], por_articulo=1, version=version)]
    articulos = _articulosDelTema(det, historial)
    protocolos = db.buscar_articulos(articulos, por_articulo=1, version=version) if articulos else []
    forzados = criterios + protocolos
    encontrados = _buscarContexto(pregunta, historial, k, version)
    log.info("Búsqueda: %.2fs", time.perf_counter() - inicio)
    vistos: set[int] = set()
    chunks = []
    for c in forzados + encontrados:
        if c["id"] not in vistos:
            vistos.add(c["id"])
            chunks.append(c)

    # Si hay un tema crítico, el aviso se entrega aunque falle el modelo o no haya resultados.
    nivel_regla = det.minimo
    if not chunks:
        nivel = nivel_regla if nivel_regla != "no_aplica" else "indeterminada"
        return MensajeOut(
            respuesta="Esto no consta en el reglamento.",
            gravedad=nivel,
            aviso=seguridad.aviso(nivel_regla, det.urgente, perfil),
            fuentes=[],
        )

    try:
        salida = llm.generate(llm.build_user_prompt(pregunta, chunks, perfil, historial))
    except RuntimeError as exc:
        if nivel_regla in ("grave", "gravisima"):
            return MensajeOut(
                respuesta="En este momento no pude generar una respuesta.",
                gravedad=nivel_regla,
                aviso=seguridad.aviso(nivel_regla, det.urgente, perfil),
                fuentes=[],
            )
        raise LLMNoDisponible(str(exc)) from exc

    gravedad_llm, respuesta = llm.parse_salida(salida)
    if gravedad_llm == "indeterminada":
        gravedad = nivel_regla if nivel_regla != "no_aplica" else "indeterminada"
    else:
        gravedad = seguridad.mayor(gravedad_llm, nivel_regla)

    fuentes = [
        Fuente(
            version=c["version"],
            capitulo=c["capitulo"],
            articulo=c["articulo"],
            pagina=c["pagina"],
            extracto=c["contenido"][:300],
            score=round(c["score"], 5),
        )
        for c in chunks
    ]
    return MensajeOut(
        respuesta=respuesta,
        gravedad=gravedad,
        aviso=seguridad.aviso(gravedad, det.urgente, perfil),
        fuentes=fuentes,
    )


def _obtenerRolIdPorPerfil(perfil: str, conn) -> int:
    """Rol del consultante anónimo, a partir del perfil recibido."""
    row = conn.execute(
        """SELECT id FROM roles WHERE lower(nombre) = lower(%s) ORDER BY id LIMIT 1""",
        (perfil,),
    ).fetchone()
    if row:
        return row["id"]

    # Garantiza que la consulta anónima se pueda registrar aunque el rol no esté creado.
    conn.execute(
        """INSERT INTO roles (nombre) VALUES (%s) ON CONFLICT (nombre) DO NOTHING""",
        (perfil,),
    )
    row = conn.execute(
        """SELECT id FROM roles WHERE lower(nombre) = lower(%s) ORDER BY id LIMIT 1""",
        (perfil,),
    ).fetchone()
    if not row:
        raise RuntimeError(f"No se pudo obtener el rol '{perfil}'")
    return row["id"]


def _resolverSesion(usuario_id: UUID | None, perfil: str, conn) -> tuple[UUID | None, int]:
    """Si hay usuario autenticado usa su rol; si no, registra solo el rol del consultante."""
    if usuario_id is not None:
        row = conn.execute(
            """SELECT rol_id FROM usuarios WHERE id = %s""",
            (usuario_id,),
        ).fetchone()
        if row:
            return usuario_id, row["rol_id"]
    return None, _obtenerRolIdPorPerfil(perfil, conn)


def verificarConsulta(consulta_id: UUID, usuario_id: UUID | None, conn) -> None:
    row = conn.execute(
        """SELECT user_id FROM consultas WHERE id = %s""",
        (consulta_id,),
    ).fetchone()
    if not row:
        raise ConsultaNoEncontrada("Consulta no encontrada")

    # Las consultas anónimas no tienen dueño; las de un usuario solo las ve su dueño.
    duenio = row["user_id"]
    if duenio is not None and duenio != usuario_id:
        raise ConsultaNoEncontrada("Consulta no encontrada")


def obtenerHistorial(consulta_id: UUID, conn, limite: int = MAX_HISTORIAL) -> list[dict]:
    """Últimos turnos de la sesión, en orden cronológico para el prompt del modelo."""
    filas = conn.execute(
        """SELECT mensaje, respuesta
           FROM consulta_logs
           WHERE consulta_id = %s
           ORDER BY fecha_creacion DESC, id DESC
           LIMIT %s""",
        (consulta_id, limite),
    ).fetchall()
    return list(reversed(filas))


def guardarLog(consulta_id: UUID, mensaje: str, respuesta: str, conn) -> None:
    conn.execute(
        """INSERT INTO consulta_logs (consulta_id, mensaje, respuesta)
           VALUES (%s, %s, %s)""",
        (consulta_id, mensaje, respuesta),
    )


def _registrarReporte(
    resultado: MensajeOut,
    consulta_id: UUID,
    usuario_id: UUID | None,
    mensaje: str,
    perfil: str,
    conn,
) -> None:
    """Genera el reporte interno cuando la gravedad estimada lo requiere.

    El chat sigue funcionando aunque el reporte no se pueda guardar.
    """
    reporte, creado = reporte_svc.registrarReporteDesdeConsulta(
        consulta_id=consulta_id,
        emisor_id=usuario_id,
        gravedad_chat=resultado.gravedad,
        mensaje=mensaje,
        respuesta=resultado.respuesta,
        perfil=perfil,
        temas=seguridad.detectar(mensaje).temas,
        conn=conn,
    )
    if not reporte:
        return

    resultado.reporte_id = reporte["id"]
    accion = "generó" if creado else "actualizó"
    nota = (
        f"Se {accion} el reporte interno N.º {reporte['id']} para que el encargado "
        "de convivencia escolar lo evalúe."
    )
    resultado.aviso = f"{resultado.aviso} {nota}".strip() if resultado.aviso else nota


def crearConsultaConMensaje(
    usuario_id: UUID | None,
    mensaje: str,
    conn,
    perfil: str = "estudiante",
    version: str | None = None,
    k: int = 6,
) -> MensajeOut:
    """Crea una sesión de consulta (autenticada o anónima) y guarda el primer turno."""
    usuario_id, rol_id = _resolverSesion(usuario_id, perfil, conn)
    conn.commit()  # no dejar una transacción abierta mientras responde el modelo
    resultado = enviarMensaje(mensaje, perfil, version, k)

    try:
        consulta = conn.execute(
            """INSERT INTO consultas (user_id, rol_usuario_id, severidad, detalles)
               VALUES (%s, %s, %s, %s)
               RETURNING id""",
            (usuario_id, rol_id, resultado.gravedad, mensaje),
        ).fetchone()
        if not consulta:
            raise RuntimeError("No se pudo crear la consulta")

        guardarLog(consulta["id"], mensaje, resultado.respuesta, conn)
        conn.commit()
    except Exception:
        conn.rollback()
        raise

    resultado.consulta_id = consulta["id"]
    _registrarReporte(resultado, consulta["id"], usuario_id, mensaje, perfil, conn)
    return resultado


def continuarConsulta(
    consulta_id: UUID,
    usuario_id: UUID | None,
    mensaje: str,
    conn,
    perfil: str = "estudiante",
    version: str | None = None,
    k: int = 6,
) -> MensajeOut:
    """Continúa una sesión existente usando los últimos mensajes como contexto."""
    verificarConsulta(consulta_id, usuario_id, conn)
    historial = obtenerHistorial(consulta_id, conn)
    conn.commit()  # no dejar una transacción abierta mientras responde el modelo
    resultado = enviarMensaje(mensaje, perfil, version, k, historial)

    try:
        guardarLog(consulta_id, mensaje, resultado.respuesta, conn)
        conn.commit()
    except Exception:
        conn.rollback()
        raise

    resultado.consulta_id = consulta_id
    _registrarReporte(resultado, consulta_id, usuario_id, mensaje, perfil, conn)
    return resultado


def obtenerLogs(consulta_id: UUID, usuario_id: UUID | None, conn) -> list[dict]:
    """Historial completo de una sesión, del mensaje más antiguo al más reciente."""
    verificarConsulta(consulta_id, usuario_id, conn)
    return conn.execute(
        """SELECT id, consulta_id, mensaje, adjunto, respuesta, fecha_creacion
           FROM consulta_logs
           WHERE consulta_id = %s
           ORDER BY fecha_creacion ASC, id ASC""",
        (consulta_id,),
    ).fetchall()


def obtenerConsultaPorId(id: UUID, conn, usuario_id: UUID | None = None):
    data = conn.execute(
        """SELECT user_id, rol_usuario_id, severidad, detalles, fecha_creacion
           FROM consultas
           WHERE id = %s""",
        (id,),
    ).fetchone()
    if not data:
        return None
    if data["user_id"] is not None and data["user_id"] != usuario_id:
        return None
    return data