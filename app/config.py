import os
from datetime import time

from dotenv import load_dotenv

load_dotenv()


def _req(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"Falta la variable de entorno {name}")
    return value


def _hora(name: str, default: str) -> time:
    value = os.environ.get(name, default)
    try:
        return time.fromisoformat(value)
    except ValueError as exc:
        raise RuntimeError(
            f"{name} debe tener formato HH:MM (por ejemplo {default})"
        ) from exc


# --- Base de datos (Supabase) ---
DATABASE_URL = _req("DB_URL")

# --- Seguridad de tu API ---
JWT_SECRET = _req("JWT_SECRET")
JWT_ALGORITHM = os.environ.get("JWT_ALGORITHM", "HS256")
JWT_EXPIRATION_MINUTES = int(os.environ.get("JWT_EXPIRATION_MINUTES", "60"))

# --- Acceso delegado (apoderado solicitado desde el portal del estudiante) ---
# Vigencia del token temporal que representa al apoderado.
DELEGATED_TOKEN_MINUTES = int(os.environ.get("DELEGATED_TOKEN_MINUTES", "15"))
# Modo demostración: devuelve el token en la respuesta en lugar de enviarlo
# por correo. En producción debe ser false y entregarse solo por email.
EXPOSE_DELEGATED_TOKEN = os.environ.get(
    "EXPOSE_DELEGATED_TOKEN", "true"
).strip().lower() in {"1", "true", "yes", "si", "sí"}

# --- Embeddings (locales, gratis) ---
EMBEDDING_MODEL = os.environ.get("EMBEDDING_MODEL", "intfloat/multilingual-e5-small")  # 384 dims

# --- LLM: lista ordenada de backends; se prueba el siguiente si uno falla ---
# Valores: "opencode", "openai"
LLM_BACKENDS = [b.strip() for b in os.environ.get("LLM_BACKENDS", "openai").split(",") if b.strip()]
LLM_TIMEOUT = float(os.environ.get("LLM_TIMEOUT", "120"))

# Backend "openai" (cualquier API compatible: OpenRouter, Groq, Gemini-compat, OpenAI...)
LLM_BASE_URL = os.environ.get("LLM_BASE_URL")
LLM_API_KEY = os.environ.get("LLM_API_KEY")
LLM_MODEL = os.environ.get("LLM_MODEL")

# --- Departamento que atiende las solicitudes de agendamiento ---
DEPARTAMENTO_CONVIVENCIA = os.environ.get(
    "DEPARTAMENTO_CONVIVENCIA", "Convivencia Escolar"
)

# --- Horario permitido para agendar citas ---
CITA_HORA_INICIO = _hora("CITA_HORA_INICIO", "08:00")
CITA_HORA_FIN = _hora("CITA_HORA_FIN", "16:00")
if CITA_HORA_FIN <= CITA_HORA_INICIO:
    raise RuntimeError("CITA_HORA_FIN debe ser posterior a CITA_HORA_INICIO")
