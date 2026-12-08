from contextlib import asynccontextmanager
from fastapi import FastAPI
from app.database import pool
from app.routers import (
    agenda,
    auth,
    caso,
    cita,
    consulta,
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
from app.services import embeddings

@asynccontextmanager
async def lifespan(app: FastAPI):
    embeddings.warmup()
    pool.open()
    yield
    pool.close()

app = FastAPI(lifespan=lifespan)
app.include_router(auth.router)
app.include_router(usuario.router)
app.include_router(rol.router)
app.include_router(curso.router)
app.include_router(estudiante.router)
app.include_router(jefatura.router)
app.include_router(departamento.router)
app.include_router(notificacion.router)
app.include_router(publicacion.router)
app.include_router(caso.router)
app.include_router(reporte.router)
app.include_router(consulta.router)
app.include_router(solicitud_agendamiento.router)
app.include_router(cita.router)
app.include_router(agenda.router)
