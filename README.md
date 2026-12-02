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
CITA_HORA_INICIO=08:00
CITA_HORA_FIN=16:00
DEPARTAMENTO_CONVIVENCIA=Convivencia Escolar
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

Las rutas de gestión (usuarios, roles, casos, departamentos, solicitudes de agendamiento y citas) son públicas para poder probar el backend directamente. Las rutas de consultas aceptan el token de forma opcional: si se envía, la consulta queda asociada a ese usuario y solo él puede continuarla o ver sus logs; sin token, la consulta es anónima. La ruta `/consultas/health` permanece pública.

## Notificaciones y publicaciones

Las notificaciones disponibles se gestionan con `/notificaciones/`. Permiten
filtrar por receptor, estado de lectura y tipo.

Además, el backend genera notificaciones automáticamente al completar estas
operaciones:

- **Solicitud publicada:** notifica a los usuarios del departamento
  `Convivencia Escolar` (configurable con `DEPARTAMENTO_CONVIVENCIA`).
- **Solicitud respondida:** notifica al solicitante con la decisión y, si
  corresponde, la fecha y hora de la cita.
- **Cita creada:** notifica al solicitante y a todos los participantes.
- **Cita reagendada:** notifica a los participantes de la cita anterior y a
  `Convivencia Escolar`.
- **Caso creado:** notifica al encargado y a los participantes; si no hay
  encargado, notifica a los usuarios del departamento asignado.
- **Publicación publicada:** notifica a los usuarios de los roles de audiencia.
  Si la publicación no tiene audiencias, notifica a todos los usuarios.

Las notificaciones se guardan con estado `pendiente` y quedan disponibles en
`GET /notificaciones/`.

Las publicaciones se gestionan con `/publicaciones/`. Cada publicación puede
dirigirse a uno o varios roles mediante la tabla N:M
`publicacion_audiencias`. Al crear o actualizar una publicación, las audiencias
se indican con `audiencias_ids`.

## Casos y participantes

Al crear un caso se pueden enviar `participantes` con `usuario_id` y
`rol_en_caso`. Tanto el listado (`GET /casos/`) como el detalle
(`GET /casos/{id}`) devuelven la lista de participantes.

`PATCH /casos/actualizar/{id}` acepta `participantes` para reemplazar la lista
completa: enviar `[]` quita a todos, o se puede enviar solo la lista final que
debe quedar. Además, se puede agregar o quitar un participante individualmente:

- `POST /casos/{id}/participantes`
- `DELETE /casos/{id}/participantes/{usuario_id}`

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

## Agendamiento de citas

El agendamiento usa las tablas `solicitudes_agendamiento`, `citas` y
`cita_participantes` de `app/database/bd.sql`. Al igual que casos, los
endpoints son públicos.

### Estados

- **Solicitud:** `no_publicada`, `pendiente`, `aprobada`, `rechazada`, `modificada`.
- **Cita:** `programada`, `completada`, `cancelada`, `reagendada`.

Una solicitud `no_publicada` es un borrador: queda oculta del listado general,
puede editarse y luego se publica con `POST /solicitudes-agendamiento/{id}/publicar`.
Esto permite que el chat precargue datos y el usuario los confirme antes de que
la solicitud sea visible. El listado solo incluye borradores con
`?incluir_no_publicadas=true`.

### Disponibilidad de horarios

- Solo se puede agendar de lunes a viernes.
- El horario permitido se configura con `CITA_HORA_INICIO` y `CITA_HORA_FIN`
  (por defecto `08:00` y `16:00`). La cita debe comenzar y terminar el mismo día.
- No puede existir solapamiento con otra cita `programada` para ninguno de los
  involucrados: el solicitante y todos los participantes de la cita.
- La validación se aplica al crear una cita, al editarla y al aprobar o
  modificar una solicitud.
- Al reagendar, la cita anterior pasa a `reagendada` y deja de bloquear horarios.

### Solicitudes de agendamiento

| Método | Ruta | Descripción |
| --- | --- | --- |
| `GET` | `/solicitudes-agendamiento/` | Lista solicitudes. Filtros: `estado`, `solicitante_id`, `incluir_no_publicadas`. |
| `POST` | `/solicitudes-agendamiento/crear` | Crea una solicitud (por defecto `no_publicada`; también acepta `pendiente`). |
| `GET` | `/solicitudes-agendamiento/{id}` | Obtiene una solicitud con sus citas. |
| `PATCH` | `/solicitudes-agendamiento/actualizar/{id}` | Edita una solicitud `no_publicada`. |
| `POST` | `/solicitudes-agendamiento/{id}/publicar` | Pasa la solicitud a `pendiente`. |
| `POST` | `/solicitudes-agendamiento/{id}/responder` | Aprueba, modifica o rechaza. |
| `DELETE` | `/solicitudes-agendamiento/eliminar/{id}` | Elimina la solicitud y sus citas en cascada. |

Para responder se envía `decision`, el `encargado_id` y, al aprobar o
modificar, el día, la hora y la duración:

- `aprobar`: crea la cita con la fecha, hora y duración indicadas y deja la solicitud `aprobada`.
- `modificar`: igual que aprobar, pero deja la solicitud `modificada`.
- `rechazar`: deja la solicitud `rechazada` sin crear cita; no requiere horario.

El `encargado_id` debe existir y pertenecer al departamento
`Convivencia Escolar`. La cita se crea automáticamente con el encargado y el
solicitante como participantes.

```json
{
  "decision": "aprobar",
  "encargado_id": "00000000-0000-0000-0000-000000000000",
  "fecha": "2026-12-10",
  "hora_inicio": "10:00",
  "duracion_minutos": 30,
  "modalidad": "presencial",
  "url_reunion": null
}
```

`hora_fin` se calcula sumando `duracion_minutos` a `hora_inicio` y la cita se
crea en estado `programada`. Se aplican las mismas reglas de disponibilidad
que en `POST /citas/crear`.

### Citas

| Método | Ruta | Descripción |
| --- | --- | --- |
| `GET` | `/citas/` | Lista citas. Filtros: `estado`, `solicitud_id`, `solicitante_id`, `incluir_no_publicadas`. |
| `POST` | `/citas/crear` | Crea una cita indicando `solicitud_id`. |
| `GET` | `/citas/{id}` | Obtiene una cita con sus participantes. |
| `PATCH` | `/citas/actualizar/{id}` | Edita la cita y/o reemplaza sus participantes. |
| `POST` | `/citas/{id}/reagendar` | Marca la cita como `reagendada` y crea una nueva solicitud enlazada con `solicitud_inicial`. |
| `DELETE` | `/citas/eliminar/{id}` | Elimina la cita; la solicitud se conserva. |

### Agenda del encargado

`GET /agenda?encargado_id=<uuid>&desde=2026-12-01&hasta=2026-12-31&estado=programada`

Devuelve las citas de un usuario que pertenezca al departamento
`Convivencia Escolar`, agrupadas por día y ordenadas por hora. El encargado
puede aparecer como solicitante o como participante. `desde`, `hasta` y
`estado` son opcionales.

```json
{
  "encargado_id": "...",
  "encargado_nombre": "Ana Pérez",
  "departamento": "Convivencia Escolar",
  "desde": "2026-12-01",
  "hasta": "2026-12-31",
  "total": 2,
  "dias": [
    {
      "fecha": "2026-12-10",
      "total": 2,
      "citas": ["..."]
    }
  ]
}
```
