# Importar desde Excel

**Más opciones → Importar desde Excel** (solo administrador). Sirve para cargar muchos datos de una vez, por ejemplo al traspasar las planillas antiguas o al cargar los horarios de un mes.

## Flujo

1. **Descargar el formato.** Se elige «Todo (libro completo)» o una sola hoja. El archivo trae:
   - **Instrucciones:** pasos, y para cada hoja sus columnas, si son obligatorias, qué escribir y un ejemplo.
   - **Una hoja por tipo de dato.** Las columnas obligatorias llevan `*`. Cada título tiene un comentario con ayuda y las columnas de opciones fijas traen lista desplegable.
   - **Listas (solo consulta, no se importa):** alumnos (apodo), planes, bloques, profesores y servicios tal como están escritos en el sistema, más las opciones fijas (Sí/No, Pagado/Pendiente, medios de pago…). Alimenta los desplegables. Lo nuevo del mismo archivo se escribe directamente en su hoja.
2. **Subir el archivo completado (.xlsx).** El sistema revisa todas las filas **sin guardar nada** y muestra cuántas están listas, cuántas ya existen (se omiten) y cuántas tienen errores, con el motivo de cada una.
3. **Confirmar.** Se guardan las filas listas con una barra de avance. Si hay filas con error, hay que corregirlas en el Excel o marcar «Importar igual las filas correctas». Al terminar se puede descargar un informe con el resultado de cada fila.

## Hojas y orden de importación

Las hojas se procesan en este orden, así una hoja puede usar lo que se crea en otra anterior del mismo archivo (por ejemplo, un alumno nuevo y su plan):

| Hoja | Qué crea | Cómo se guarda |
|---|---|---|
| Horarios OpenBox | Bloques (nombre, días, horario, cupos, profesor, plazo de cancelación) | Tabla `blocks` |
| Servicios extra | Servicios con su cobro (mensual o por clase) y precios | `save_extra_service` |
| Planes | Catálogo de planes | Mismas validaciones que la página Planes (`lib/plan_admin.py`) |
| Alumnos | Ficha, apodo, correo, teléfono, fecha de nacimiento | `students` y `student_contacts` |
| Planes y pagos | Plan asignado al alumno con su pago (pagado o pendiente) | `assign_plan_and_payment` |
| Horarios servicios | Clases de un servicio (fecha, hora, duración, cupos, profesor) | `activity_sessions` |
| Asistencia OpenBox | Inscripción a un bloque y, si se indica, la asistencia | `enrollments` y `save_class_attendance` |
| Inscripciones servicios | Inscripción a una clase de servicio y su asistencia | `activity_enrollments` y `save_class_attendance` |
| Clases personalizadas | Clase con 1 o 2 personas, asistencia y estado | `personal_sessions`, `personal_session_students` y `save_class_attendance` |
| Pagos servicios | Cobros pagados de servicios (por mes o por clase) | `register_service_payment_batch` |

Las cuentas del equipo **no se importan**: requieren contraseña y no deben quedar en un Excel. Se crean en Profesores.

## Reglas

- **Mismas reglas que al cargar a mano:** cada inscripción a OpenBox descuenta una clase del plan vigente y respeta los cupos; la asistencia de personalizadas descuenta del plan; los pagos no pueden tener fecha futura y un plan pagado necesita medio de pago.
- **Sin duplicados:** lo que ya existe se omite. Los alumnos se comparan por apodo; los planes, bloques y servicios por nombre; los planes de alumnos por alumno, plan y fecha de inicio; y las clases por fecha y hora. Los pagos llevan un identificador estable, así que volver a subir el mismo archivo no los repite.
- **Personas externas:** en servicios y personalizadas, si el nombre no corresponde a un alumno se registra como persona externa y la revisión lo avisa.
- **«Ya usadas» en Planes y pagos:** solo para traspasar un plan a medio usar. No se debe llenar si también se importa la asistencia de ese plan, porque las clases se descontarían dos veces.
- **Formatos aceptados:** fechas como día/mes/año (también fechas reales de Excel), horas de 24 horas (`18:30`, `9`, `9.15`), montos con o sin puntos y días como `Lun a Vie` o `Lun, Mié, Vie`.
- Máximo 2.000 filas por hoja. Todo cambio queda en el Registro de cambios.

## Código

- `lib/importer.py`: definición de las hojas, lectura, revisión fila por fila, guardado y el formato descargable.
- `views/importar.py`: la página. No usa `st.stop()` en el flujo normal, para que `app.py` retire la capa de carga.
- Pruebas: `tests/test_importer.py`.
