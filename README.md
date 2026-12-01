Sistema de Gestion de Convivencia Escolar

API backend con FastAPI para gestionar usuarios y consultar el reglamento interno.

## Variables de entorno

Crear un archivo `.env` con:

```env
DB_URL=postgresql://usuario:contraseña@host/base
JWT_SECRET=una-clave-secreta-larga-y-aleatoria
JWT_ALGORITHM=HS256
JWT_EXPIRATION_MINUTES=60
LLM_BASE_URL=https://api.example.com/v1
LLM_API_KEY=tu-clave
LLM_MODEL=nombre-del-modelo
```

## Inicio de sesión

Crear o actualizar usuarios con una contraseña de al menos 8 caracteres.

```http
POST /auth/login
Content-Type: application/json

{
  "correo": "usuario@liceo.cl",
  "contrasena": "ClaveSegura123"
}
```

La respuesta contiene un token Bearer:

```json
{
  "access_token": "...",
  "token_type": "bearer"
}
```

Enviar el token en las rutas protegidas:

```http
Authorization: Bearer <access_token>
```

Las rutas de gestión (usuarios, roles, casos y departamentos) son públicas para poder probar el backend directamente. Las rutas de consultas aceptan el token de forma opcional: si se envía, la consulta queda asociada a ese usuario y solo él puede continuarla o ver sus logs; sin token, la consulta es anónima. La ruta `/consultas/health` permanece pública.

## Reportes generados por el chat

Cuando el asistente estima que la situación descrita es **grave** o **gravisima**, además de responder crea automáticamente un reporte interno (`reportes.tipo = 'alerta'`) vinculado a la consulta. El umbral se puede cambiar con `REPORTE_GRAVEDAD_MINIMA` (por defecto `grave`).

- La respuesta del chat incluye `reporte_id` cuando se generó o actualizó un reporte.
- El reporte queda en estado `Nuevo` para que lo evalúe el encargado.
- Los reportes se agrupan por gravedad con `GET /reportes/por-gravedad` (crítica, alta, media, baja) y se pueden filtrar por estado con `?estado=Nuevo`.
- La evaluación se registra con `PATCH /reportes/{id}/evaluar` (requiere token) y guarda la fecha y, opcionalmente, la gravedad corregida.

En una base existente, aplicar la migración:

```bash
psql "$DB_URL" -f app/database/migraciones/001_reportes_ia.sql
```