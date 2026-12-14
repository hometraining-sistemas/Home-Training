# Home Training · Documentación del sistema

Aplicación web interna del gimnasio (Streamlit + Supabase) para gestionar alumnos, planes, pagos, horarios, inscripciones por WhatsApp, asistencia, servicios extra, profesores e indicadores. Reemplaza las planillas de Excel.

## 1. Acceso y sesión
- Se ingresa con **correo y contraseña** (Supabase Auth). La cuenta debe estar **activa**; si no, el sistema avisa que el administrador debe activarla.
- La sesión se **recuerda 7 días** con una cookie del navegador: al cerrar la pestaña o recargar se entra sin escribir la clave. Se renueva sola mientras se usa.
- **Cerrar sesión** borra la cookie y cierra solo la sesión de ese dispositivo.
- Una cuenta desactivada no puede volver a entrar aunque tenga la cookie guardada.
- Seguridad: cada usuario consulta la base con su propio token, así que las reglas por fila (RLS) se aplican siempre. Todo cambio queda en `audit_log`, un registro que no se puede editar ni borrar.

## 2. Roles

| Rol | Qué ve | Qué puede hacer |
|---|---|---|
| **Administrador** (`admin`) | Todo el sistema | Gestionar alumnos, planes, pagos, horarios, inscripciones, asistencia, servicios, profesores, indicadores, exportaciones y el registro de cambios |
| **Profesor** (`teacher`) | Solo «Clases y asistencia» | Ver la agenda de todas las clases del equipo, pasar asistencia a su nombre y agregar a una persona que llegó sin reserva (buscándola o creando una ficha mínima). **No** ve teléfonos, correos ni pagos, y no corrige registros ya guardados |

Datos de una cuenta (`profiles`): nombre completo, correo de acceso, rol, si está activa y fecha de creación. Solo el administrador crea cuentas, cambia contraseñas, edita el rol y activa o desactiva el acceso (página Profesores).

## 3. Menú del administrador
Principales: Resumen, Alumnos, Asistencia, Reagendar, Pagos, Horarios, Clases personalizadas, Servicios extra.
En «Más opciones»: Planes, Profesores, Indicadores, Registro de cambios, Exportar a Excel e Importar desde Excel.
También existe la página Inscripciones WhatsApp, a la que se entra desde el Resumen.

### Resumen
Muestra el día: clases, alumnos, pagos pendientes y cupos. Tiene accesos rápidos a «Pasar asistencia» e «Inscripciones WhatsApp».

### Alumnos
- **Datos de un alumno nuevo:** nombre completo (obligatorio), apodo único (cómo escribe su nombre en WhatsApp), correo, teléfono y fecha de nacimiento (opcional). Opcionalmente se le asigna un plan al crearlo: tipo de plan, fecha de inicio, días de vigencia, estado del pago, medio de pago y monto.
- **Editar datos:** los mismos campos, más si el alumno está activo.
- **Ficha del alumno:** plan vigente, clases restantes, vencimiento, edad y pagos. Desde aquí se puede **Renovar plan** o **Registrar pago** (del plan actual o de uno nuevo; el medio de pago es efectivo, transferencia, débito, crédito u otro).
- Hay búsqueda por nombre o apodo y filtros.
- **Control de edad:** si el plan tiene edad máxima (por ejemplo, el Plan Estudiante), el sistema avisa cuando el alumno la supera.
- Dónde se guarda: `students` (nombre, apodo, activo, datos incompletos, cómo se registró, quién lo creó) y `student_contacts` (teléfono, correo y fecha de nacimiento; solo los lee el administrador).

### Planes (catálogo)
- **Campos:** nombre, tipo (OpenBox o Personalizado), precio en CLP, vigencia en días, duración en meses, clases OpenBox (o ilimitadas), clases personalizadas, sesiones de Recovery, edad máxima (0 = sin límite), clases por semana (0 = sin límite), bloques permitidos (vacío = todos), personas por clase (1 o 2), horario (cualquiera, peak o no peak), notas y si está disponible para asignar.
- **Acciones:** crear, editar, desactivar o eliminar. Se puede buscar por nombre y filtrar por tipo o estado.

### Planes de alumnos (`student_plans`)
Cada plan asignado a un alumno guarda una copia del plan: nombre, clases OpenBox totales y usadas, personalizadas totales y usadas, Recovery totales y usadas, inicio, vencimiento y estado (vigente, agotado o cancelado).

**Reglas:**
- Si las clases OpenBox quedan vacías (NULL), el plan es ilimitado.
- Al reservar un bloque se descuenta una clase del plan vigente que vence antes.
- Cancelar dentro del plazo del bloque devuelve la clase. Fuera de plazo, el administrador decide si la devuelve.
- El plan vence por fecha o cuando se agotan las clases, lo que ocurra primero.

### Pagos
- **Vistas:** Por cobrar, Historial, Resumen anual y Planes, además de la planilla de pagos.
- **Acciones:** registrar un pago (en lote), cobrar pendientes, asignar un plan con su pago, anular indicando el motivo y agregar clases personalizadas.
- **Datos de un pago:** monto, medio, estado (pendiente, pagado o anulado), motivo de anulación, fecha de pago, mes que se paga, y el plan o servicio al que corresponde.

### Horarios (bloques OpenBox y actividades)
- **Datos de un bloque:** nombre, días de la semana, hora de inicio y término, cupos, profesor, días de anticipación y hora límite para cancelar, y si está activo.
- El sistema genera las clases por fecha (`block_sessions`), cada una con su cupo y profesor.
- También se configuran las franjas peak y no peak.

### Inscripciones WhatsApp
- **Crear mensaje:** se elige la actividad y la fecha. El calendario solo deja elegir días con clases. El mensaje lista los bloques con sus cupos y pone primero a los que ya tienen reserva; las reservas reagendadas aparecen como «(Recuperada)».
- **Revisión:** se pega la lista de WhatsApp y el sistema reconoce los nombres, alerta repetidos y no encontrados, y permite resolverlos antes de confirmar.
- **Inscritos:** se puede reagendar o cancelar cada reserva.

### Reagendar
Se busca al alumno y se ven sus próximas reservas de OpenBox y sus faltas de los últimos 30 días. Al reagendar, el calendario muestra solo los días con horario de OpenBox y luego se elige el bloque. El alumno conserva su clase: no se descuenta otra.

### Asistencia
- **Clases del día:** agenda de todas las modalidades (OpenBox, personalizadas, actividades y servicios). Se abre la lista y se marca «Asistió» o «No asistió», o se usa «Marcar todos».
- Se puede agregar a un alumno que no se anotó: buscándolo o creando una ficha mínima con nombre y apodo.
- **Registro mensual (solo administrador):** muestra cada clase, quién la registró y cuáles faltan. Se filtra por mes, profesor y tipo, y se descarga como Excel.

### Clases personalizadas
Se agenda con profesor, fecha, hora, duración, hasta 2 personas (alumnos o externos) y notas. Luego se da por realizada o se cancela. La clase se descuenta del plan al marcar la asistencia.

### Servicios extra (Yoga, Box, Recovery, etc.)
- **Datos de un servicio:** nombre, precio para alumnos, precio para externos, modo de cobro (mensual o por clase) y si está activo.
- Tiene inscritos (alumnos o externos), sesiones con profesor, asistencia, cobros y su propio mensaje de WhatsApp.

### Profesores
- Crear la cuenta (nombre, correo y contraseña inicial), cambiar la contraseña, y editar el nombre, correo, rol y acceso.
- Ver la ficha de cada integrante.
- **Asistencia del equipo:** confirmar presencia por clase, mañana, tarde o día completo, con observaciones.
- **Registro de clases del equipo:** quién registró cada clase. Se descarga en Excel.

### Indicadores
Asistencia por día y por bloque, mapa de ocupación, alumnos en riesgo, planes por vencer en 14 días, tasa de renovación, clases adeudadas, alumnos sobre el límite semanal e ingresos por servicio extra. Se pueden filtrar por período. También existen vistas `reporting.*` para Data Studio.

### Registro de cambios
Historial de `audit_log`, filtrable por tabla, usuario y acción.

### Exportar a Excel
Se puede exportar el libro completo o una sola hoja. Las hojas disponibles son: Alumnos (con opción de incluir teléfono, correo y fecha de nacimiento), Planes de alumnos, Pagos, Asistencia OpenBox, Inscripciones OpenBox, Servicios extra · inscripciones, Servicios extra · clases, Clases personalizadas, Horarios OpenBox, Catálogo de planes (con todos los campos del plan), Servicios y precios, y Equipo.

Formato de los archivos: fechas y horas reales de Chile, montos en `$`, filtros en cada columna y la primera fila fija. Cada exportación queda anotada en el registro de cambios.

### Importar desde Excel
Carga masiva en tres pasos: se descarga el formato, se completa y se sube. El sistema revisa cada fila sin guardar nada (listas, ya existentes y con error, con el motivo) y solo guarda al confirmar. Al final se descarga un informe con el resultado de cada fila.

- **Hojas:** Horarios OpenBox, Servicios extra, Planes, Alumnos, Planes y pagos, Horarios servicios, Asistencia OpenBox, Inscripciones servicios, Clases personalizadas y Pagos servicios. Se importan en ese orden, así una hoja puede usar lo creado en otra del mismo archivo.
- **Formato:** hoja Instrucciones, columnas obligatorias con `*`, ayuda en cada título, listas desplegables y una hoja «Listas» de solo consulta (no se importa) con los alumnos, planes, bloques, profesores y servicios existentes.
- **Reglas:** se guarda por los mismos caminos que la app (cupos, descuento de clases, validaciones de pagos); lo que ya existe se omite, así que subir el mismo archivo no duplica datos. Las cuentas del equipo no se importan.
- Detalle completo en [importar.md](importar.md).

## 4. Tablas principales (Supabase)
`profiles`, `students`, `student_contacts`, `plans`, `student_plans`, `student_billing`, `payments`, `payment_batches`, `blocks`, `block_sessions`, `time_slots`, `whatsapp_lists`, `enrollments`, `attendance`, `personal_sessions`, `personal_session_students`, `activities`, `activity_sessions`, `activity_enrollments`, `activity_attendance`, `extra_services`, `service_participants`, `service_sessions`, `service_attendance`, `teacher_presence` y `audit_log`.

El esquema completo está en `supabase/migrations/`. El diagrama de relaciones está en `docs/modelo_datos.md`.
