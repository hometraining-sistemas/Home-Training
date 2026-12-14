# Inscripciones de OpenBox y actividades por WhatsApp

La entrada está en **Resumen → Inscripciones WhatsApp**. La página está registrada para navegación, pero no se repite en «Más opciones».

## Preparar clases

- OpenBox usa los bloques y sus sesiones por fecha. En **Crear mensaje** se pueden crear las sesiones del día si aún no existen.
- Los **servicios extra** (Box, Yoga, Recovery…) se crean en el menú **Servicios extra**, con precio y modo de cobro (mensual o por clase). En su pestaña **Horarios** (también en Horarios → Servicios extra) se añaden clases eligiendo uno o varios días de la semana, hora, semanas a repetir, cupos, duración y profesor. Se pueden ir añadiendo horarios en cualquier momento; los que ya existen no se duplican.
- Los personalizados mantienen su flujo propio.

## Crear y responder mensajes

En **Crear mensaje**, elige actividad, fecha y bloques o clases. En **Cupos por clase**, ajusta la cantidad y pulsa **Actualizar cupos y mensaje**. Se modifica la capacidad de esa clase y fecha, sin cambiar los horarios habituales; no puede quedar por debajo de los inscritos existentes. Copia el mensaje con el botón del bloque de texto y envíalo al grupo de WhatsApp. Los participantes completan los números con sus nombres.

Conserva los encabezados **Actividad**, **Fecha** y **Hora** (o los bloques de OpenBox). La copia es manual; la aplicación no envía mensajes ni accede a WhatsApp.

## Importar

En **Pegar listas**, pega una o varias listas completas, incluso de actividades y fechas distintas, y pulsa **Analizar listas**. El botón funciona también desde el celular, sin atajos de teclado. La web separa cada encabezado de actividad y reconoce su fecha y horario. Las listas antiguas con bloques OpenBox también se admiten.

El mensaje analizado se recoge en un desplegable. Revisa las tarjetas de cada persona y su selector **Alumno o acción**. La barra **Confirmar inscripciones** permanece visible en el borde inferior, incluso en el celular. Revisa los nombres reconocidos. Si hay dudas, elige el alumno, omite la fila o registra una persona externa en otras actividades. OpenBox permite crear un alumno con datos pendientes. Los encabezados desconocidos, las fechas ausentes y las horas ambiguas requieren confirmación; no se asignan por defecto a otra clase.

Al confirmar, las inscripciones de todas las listas se guardan en una transacción. Si falla una fila, se revierte toda la importación. Los inscritos existentes se omiten y las cancelaciones no se reactivan al repetir el pegado. No se aceptan listas que excedan los cupos de una clase.

OpenBox conserva el descuento al reservar que ya aplica la base de datos. Las demás actividades no consumen planes de OpenBox ni crean pagos automáticamente.

## Inscritos y asistencia

**Inscritos** muestra la lista de cada clase para una fecha. OpenBox mantiene cancelación y reagendamiento; las demás actividades permiten cancelar una inscripción.

En **Asistencia**, cada clase de servicio aparece con su nombre (por ejemplo, «Box»). En **Registro mensual → Servicios extra**, cada profesor ve las clases que tiene asignadas y registra presentes/ausentes. El administrador ve todas y puede corregir registros. Un nombre inscrito queda pendiente de asistencia hasta que se registre explícitamente.

## Base de datos

Requiere ejecutar una vez `supabase/migrations/20261112_actividades_inscripciones.sql` en Supabase SQL Editor como administrador. Crea `activities`, `activity_sessions`, `activity_enrollments`, `activity_attendance` y la función transaccional `import_registration_lists`. Todas las tablas nuevas tienen RLS y auditoría. No cambia los pagos, los planes ni los datos existentes de servicios.

## Reagendar y disponibilidad de horarios

Los interruptores de **Horarios → OpenBox** guardan el estado inmediatamente. Un horario inactivo no acepta nuevas reservas; conserva sus reservas ya existentes para consultarlas o moverlas. Los tramos de personalizados tienen su propio interruptor.

Al reagendar, se muestran los horarios activos del día con cupos libres, incluso si su sesión por fecha aún no existe. La sesión faltante se crea al confirmar. El cambio completo se guarda en una transacción: la reserva anterior se cancela con devolución y la nueva reserva consume la clase correspondiente. Si el destino deja de estar disponible, el saldo y la reserva original permanecen sin cambios.

Requiere ejecutar una vez `supabase/migrations/20261112b_horarios_reagendamiento.sql`. Esta migración añade la validación de disponibilidad a las reservas de OpenBox, corrige el cálculo del plazo de cancelación y crea `reschedule_enrollment`.

En la revisión de listas, **personas por revisar** aparece en ámbar mientras haya decisiones pendientes y vuelve a verde al llegar a cero. Las opciones de alumnos se ordenan por coincidencia y similitud con el nombre pegado; al escribir dentro del selector, se usa la búsqueda del propio control.

## Interacciones y avisos de varios bloques

Elegir el alumno correcto actualiza solo el área de revisión. Abrir Reagendar actualiza la acción y su diálogo; el panel de fondo permanece visible. Al guardar una importación o un reagendamiento se refrescan los datos correspondientes.

La revisión avisa si la misma persona aparece en varios bloques OpenBox del mismo día. Compara tanto las selecciones del texto pegado como las reservas que ya se guardaron, incluso si la segunda lista solo menciona el bloque nuevo. También muestra el aviso al repetir una lista cuyas reservas en ambos bloques ya existían. Las reservas canceladas y las fechas diferentes quedan fuera de esta comparación. El aviso permite revisar el caso y mantener ambos bloques si corresponde.

## Revisión compacta

La revisión muestra primero los nombres que faltan por identificar y luego las entradas con reservas en varios bloques. Cada entrada afectada lleva su propio aviso amarillo con fecha y bloques, además de un borde y fondo amarillos.

Los alumnos identificados se agrupan en **Reconocidos y listos**, recogido inicialmente. Cada fila resume el alumno elegido, el bloque, la fecha y el nombre original cuando difiere. **Editar** abre únicamente el selector de alumno, sin obligar a revisar manualmente cada coincidencia correcta. **Acciones**, destacado en rojo, reúne las operaciones de reserva. Las filas ya inscritas, repetidas u omitidas tienen su propio desplegable.

Al resolver un nombre, su selección se conserva al pasar a la sección de reconocidos. El orden visual prioriza la atención; el guardado sigue usando las mismas inscripciones revisadas y los mismos controles de cupos y duplicados.


## Editar identidad y gestionar reservas

Cada fila tiene dos controles: **Editar** cambia a quién corresponde el nombre de WhatsApp; **Acciones** gestiona la reserva.

- En una fila aún sin guardar, **Descartar esta reserva** la quita de la importación y **Restaurar en la lista** la vuelve a incluir conservando el alumno elegido. **Cambiar fecha o bloque** prepara otro destino para esa fila; se guarda al confirmar las inscripciones.
- Para una reserva guardada, las acciones ofrecen su cancelación y, en OpenBox, reagendamiento con los mismos diálogos de Inscritos.
- Cuando hay otra reserva OpenBox guardada del mismo alumno y día, **Cancelar reserva anterior** muestra su bloque, hora y fecha y abre la confirmación de cancelación.

Las filas usan nombres más grandes, datos de bloque y fecha legibles y botones separados, manteniendo la revisión por excepciones y los avisos amarillos.
