from pydantic import BaseModel, Field
from datetime import date, datetime
from uuid import UUID

class ObtenerUsuarioOut(BaseModel):
    id: UUID
    rol: str
    departamento: str | None = None     
    nombre: str          
    apellido1: str          
    apellido2: str | None = None
    rut: str          
    correo: str | None = None
    fecha_nacimiento: date

class ListarUsuarioOut(BaseModel):
    id: UUID
    rol: str
    departamento: str | None = None
    nombre: str
    apellido1: str
    apellido2: str | None = None
    rut: str
    correo: str | None = None
    fecha_nacimiento: date | None = None

class CrearUsuarioIn(BaseModel):
    rol_id: int
    departamento_id: int | None = None
    nombre: str          
    apellido1: str          
    apellido2: str | None = None
    rut: str          
    correo: str
    fecha_nacimiento: date
    contrasena: str = Field(min_length=8, max_length=72)


class ActualizarUsuarioIn(BaseModel):
    rol_id: int | None = None
    departamento_id: int | None = None
    nombre: str | None = None
    apellido1: str | None = None
    apellido2: str | None = None
    rut: str | None = None
    correo: str | None = None
    fecha_nacimiento: date | None = None
    contrasena: str | None = Field(default=None, min_length=8, max_length=72)


class LoginIn(BaseModel):
    correo: str
    contrasena: str


class TokenOut(BaseModel):
    id_user: UUID
    access_token: str
    token_type: str = "bearer"


class SolicitarAccesoDelegadoIn(BaseModel):
    correo: str = Field(
        ...,
        min_length=3,
        max_length=150,
        description="Correo del apoderado registrado para el estudiante.",
    )


class AccesoDelegadoOut(BaseModel):
    mensaje: str
    expira_en: datetime
    token_type: str = "bearer"
    access_token: str | None = Field(
        None,
        description=(
            "Token delegado. Solo se devuelve en modo demostración; en "
            "producción se envía únicamente al correo del apoderado."
        ),
    )
