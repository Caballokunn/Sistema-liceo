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

### Acceso delegado del apoderado (modo demostración)

Desde la sesión del **estudiante** se puede solicitar un token temporal para
su apoderado. El correo se valida contra el registro oficial
(`estudiante_detalles.apoderado_id`).

```http
POST /auth/delegado/solicitar
Authorization: Bearer <token del estudiante>
Content-Type: application/json

{
  "correo": "apoderado@liceo.cl"
}
```

La respuesta incluye `expira_en` y, en modo demostración, `access_token`:

```json
{
  "mensaje": "Token delegado generado. En producción se enviaría únicamente al correo del apoderado.",
  "expira_en": "2026-12-06T22:15:00+00:00",
  "token_type": "bearer",
  "access_token": "..."
}
```

Ese token tiene como `sub` al **apoderado** y el claim `delegado_para` con el
estudiante, por lo que se usa como cualquier sesión suya:

```http
Authorization: Bearer <access_token delegado>
```

- Vigencia: `DELEGATED_TOKEN_MINUTES` (15 por defecto).
- `EXPOSE_DELEGATED_TOKEN=true` devuelve el token en la respuesta **solo para
  la demostración**. En producción debe ser `false` y el token enviarse
  únicamente por correo.
- Si se usa `EXPOSE_DELEGATED_TOKEN=false`, el token **sí queda registrado en el
  log del servidor** (`WARNING: Acceso delegado generado... token=...`) para
  poder demostrar el flujo sin exponerlo en la respuesta HTTP. El estudiante
  que consume la API no lo recibe.
- El envío real de correos **no está implementado**: las notificaciones solo se
  guardan en la tabla `notificaciones`. Por eso este flujo se apoya en el modo
  demostración.
- El token representa al apoderado, no al estudiante. Si se necesita operar
  sobre recursos creados por el estudiante, se requiere además una autorización
  delegada a nivel de recurso.

### Crear una cuenta Administradora

La API exige una cuenta Administradora para gestionar usuarios, roles y
departamentos. Si ya hay otro Administrador en la base y necesitas crear tu
propia cuenta, revisa que `.env` apunte a la base correcta y ejecuta desde la
raíz del proyecto:

```powershell
python scripts\crear_admin_inicial.py --confirm
```

El comando solicita tus datos y contraseña de forma interactiva y permite
crear más de una cuenta Administradora. Luego inicia sesión en
`POST /auth/login` para obtener tu token. No compartas la contraseña de otra
persona.

Las rutas de consultas aceptan el token de forma opcional: si se envía, la
consulta queda asociada a ese usuario y solo él puede continuarla o ver sus
logs; sin token, la consulta es anónima. `/consultas/health` permanece pública.

## Roles y permisos

Las rutas de gestión requieren autenticación. Los permisos se determinan con el
rol y departamento vigentes en la base de datos:

- **Administración:** gestiona usuarios, roles, departamentos, cursos y
  publicaciones.
- **Convivencia Escolar:** gestiona casos, reportes, solicitudes, citas,
  publicaciones y notificaciones. La agenda solo permite consultar la agenda
  del usuario autenticado.
- **Estudiantes y apoderados:** consultan sus propias solicitudes, citas,
  reportes y notificaciones; su identidad se obtiene del token al crear
  solicitudes o reportes.
- **Personal derivado:** consulta casos asignados a su departamento, con
  información confidencial ocultada, y puede actualizar su estado.
- **Profesor jefe:** consulta el estado de avance de los casos de los
  estudiantes de los cursos que tiene a cargo, sin acceder a información
  confidencial.

Administración no obtiene acceso general a los expedientes de convivencia.

## Notificaciones y publicaciones

Las notificaciones disponibles se consultan en `/notificaciones/`. Los usuarios
solo pueden consultar y marcar como leídas las notificaciones que reciben.
Convivencia y Administración pueden crear, actualizar y eliminar notificaciones.
Se puede filtrar por estado de lectura y tipo.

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

Convivencia y Administración gestionan publicaciones en `/publicaciones/`.
Cada publicación puede dirigirse a uno o varios roles mediante la tabla N:M
`publicacion_audiencias`. Al crear o actualizar una publicación, las audiencias
se indican con `audiencias_ids`. Los usuarios solo ven publicaciones publicadas
dirigidas a su rol o sin audiencia específica.

## Casos y participantes

Convivencia gestiona los casos. Personal Derivado solo ve casos asignados a su
departamento; la respuesta oculta descripción, participantes y encargado.
Al crear un caso se pueden enviar `participantes` con `usuario_id` y
`rol_en_caso`. Tanto el listado (`GET /casos/`) como el detalle
(`GET /casos/{id}`) devuelven la lista de participantes.

`PATCH /casos/actualizar/{id}` acepta `participantes` para reemplazar la lista
completa: enviar `[]` quita a todos, o se puede enviar solo la lista final que
debe quedar. Además, se puede agregar o quitar un participante individualmente:

- `POST /casos/{id}/participantes`
- `DELETE /casos/{id}/participantes/{usuario_id}`

## Cursos y jefatura

Cada curso puede tener un `profesor_jefe_id`. Al crear o actualizar un curso,
el sistema valida que el usuario tenga un rol docente; si no lo es, responde
`400`. Administración gestiona los cursos:

- `GET /cursos`
- `GET /cursos/{id}`
- `POST /cursos/crear` (`categoria`, `nivel`, `profesor_jefe_id` opcional)
- `PATCH /cursos/actualizar/{id}` (enviar `profesor_jefe_id: null` deja el curso
  sin profesor jefe)

Administración también administra los estudiantes de cada curso mediante
`estudiante_detalles`:

- `GET /cursos/{curso_id}/estudiantes`
- `POST /cursos/{curso_id}/estudiantes` con `estudiante_id`, `apoderado_id` y
  `vinculo_apoderado`. Si el estudiante no tiene fila en
  `estudiante_detalles`, `apoderado_id` es obligatorio y se crea la ficha; si
  ya existe, se mueve al curso y se conservan o actualizan solo los datos
  enviados.
- `DELETE /cursos/{curso_id}/estudiantes/{estudiante_id}` elimina la relación
  académica del estudiante con ese curso.

El sistema verifica que `estudiante_id` tenga rol estudiante y que
`apoderado_id` tenga rol apoderado. Un estudiante solo puede pertenecer a un
curso, por lo que agregarlo a otro lo mueve.

La relación con el apoderado y el vínculo también se pueden editar directamente:

- `GET /estudiantes`
- `GET /estudiantes/{estudiante_id}`
- `PATCH /estudiantes/actualizar/{estudiante_id}` con `apoderado_id` y/o
  `vinculo_apoderado` (enviar `vinculo_apoderado: null` para dejarlo vacío)

El profesor jefe consulta primero sus estudiantes y luego la trazabilidad de
uno de ellos:

- `GET /jefatura/estudiantes`
- `GET /jefatura/estudiantes/{estudiante_id}/casos`

`estudiante_id` es el `id` de `estudiante_detalles` (el mismo `id` del usuario
estudiante). El segundo endpoint solo responde si el estudiante pertenece a un
curso donde el usuario autenticado es profesor jefe; en caso contrario devuelve
`404` para no revelar estudiantes ajenos. La respuesta incluye únicamente el
resumen del caso (`titulo`), tipo, prioridad, unidad responsable
(`departamento_nombre`), estado y fecha de creación. No incluye descripción,
participantes, RUT, adjuntos, fichas clínicas, notas psicosociales ni detalles
médicos.

## Reportes generados por el chat

Cuando el asistente estima que la situación descrita es **grave** o **gravisima**, además de responder crea automáticamente un reporte interno (`reportes.tipo = 'alerta'`) vinculado a la consulta. El umbral actual es `grave`.

- La respuesta del chat incluye `reporte_id` cuando se generó o actualizó un reporte.
- El reporte queda en estado `Nuevo` para que lo evalúe el encargado.
- Los reportes se agrupan por gravedad con `GET /reportes/por-gravedad` (crítica, alta, media, baja) y se pueden filtrar por estado con `?estado=Nuevo`.
- Estudiantes y apoderados solo pueden consultar reportes que ellos mismos
  emitieron; Convivencia puede revisar y evaluar reportes.
- La evaluación se registra con `PATCH /reportes/{id}/evaluar` y guarda la
  fecha y, opcionalmente, la gravedad corregida.

El esquema actualizado, incluidas las columnas del reporte asociadas al chat,
está definido en `app/database/bd.sql`. No hay una migración incremental
incluida para bases existentes.

## Agendamiento de citas

El agendamiento usa las tablas `solicitudes_agendamiento`, `citas` y
`cita_participantes` de `app/database/bd.sql`. Estudiantes y apoderados
gestionan sus propias solicitudes y pueden cancelar sus citas; solo Convivencia
responde solicitudes y administra las citas.

### Estados

- **Solicitud:** `no_publicada`, `pendiente`, `aprobada`, `rechazada`, `modificada`.
- **Cita:** `programada`, `completada`, `cancelada`, `reagendada`.

Por defecto una solicitud se crea directamente en estado `pendiente` y notifica
a Convivencia. Una solicitud `no_publicada` es un borrador preliminar: queda
oculta del listado general, puede editarse y luego se publica con
`POST /solicitudes-agendamiento/{id}/publicar`. Esto permite que el chat
precargue datos y el usuario los confirme antes de que la solicitud sea visible.
El listado solo incluye borradores con `?incluir_no_publicadas=true`.

La respuesta de `POST /solicitudes-agendamiento/crear` incluye un `comprobante`
con `id`, `fecha_creacion` y `estado`, además de la solicitud completa como
justificativo (con RUT, nombre, rol y categoría del solicitante).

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
| `POST` | `/solicitudes-agendamiento/crear` | Crea una solicitud en `pendiente` y devuelve un comprobante (`id`, `fecha_creacion`, `estado`). El chat puede enviar `estado=no_publicada` para un borrador. |
| `GET` | `/solicitudes-agendamiento/{id}` | Obtiene una solicitud con sus citas. |
| `PATCH` | `/solicitudes-agendamiento/actualizar/{id}` | Edita una solicitud `no_publicada`. |
| `POST` | `/solicitudes-agendamiento/{id}/publicar` | Pasa la solicitud a `pendiente`. |
| `POST` | `/solicitudes-agendamiento/{id}/responder` | Convivencia aprueba, modifica o rechaza. El encargado se toma de la sesión. |
| `DELETE` | `/solicitudes-agendamiento/eliminar/{id}` | Elimina la solicitud y sus citas en cascada. |

Ejemplo de respuesta al crear una solicitud; el `comprobante` entrega los datos
mínimos y `solicitud` funciona como justificativo con los datos del solicitante:

```json
{
  "mensaje": "Solicitud de agendamiento creada exitosamente",
  "comprobante": {
    "id": "3f1c9e2a-....",
    "fecha_creacion": "2026-12-06T10:30:00",
    "estado": "pendiente"
  },
  "solicitud": {
    "id": "3f1c9e2a-....",
    "solicitante_id": "8a2d...",
    "solicitante_nombre": "Ana Pérez",
    "solicitante_rut": "12.345.678-9",
    "solicitante_rol": "Apoderado",
    "solicitante_categoria": "apoderado",
    "tipo_solicitud": "cita_justificada",
    "motivo_detallado": "Solicito reunion por inasistencias justificadas.",
    "estado": "pendiente",
    "modalidad": "presencial",
    "fecha_creacion": "2026-12-06T10:30:00",
    "citas": []
  }
}
```

Para responder se envía `decision` y, al aprobar o modificar, el día, la hora y
la duración:

- `aprobar`: crea la cita con la fecha, hora y duración indicadas y deja la solicitud `aprobada`.
- `modificar`: igual que aprobar, pero deja la solicitud `modificada`.
- `rechazar`: deja la solicitud `rechazada` sin crear cita; no requiere horario.

El `encargado_id` debe existir y pertenecer al departamento
`Convivencia Escolar`. La cita se crea automáticamente con el encargado y el
solicitante como participantes.

```json
{
  "decision": "aprobar",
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
| `PATCH` | `/citas/{id}/mi-asistencia` | El usuario autenticado confirma (`true`) o retira (`false`) su propia asistencia; usa `cita_participantes.asiste`. |
| `POST` | `/citas/{id}/reagendar` | Marca la cita como `reagendada` y crea una nueva solicitud enlazada con `solicitud_inicial`. |
| `POST` | `/citas/{id}/cancelar` | Cancela una cita programada del solicitante autenticado. |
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
