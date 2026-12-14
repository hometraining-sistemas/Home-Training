# Servicios extra

Un servicio extra (Box, Yoga, Recovery…) reúne en un solo lugar horarios, inscripciones por WhatsApp, asistencia y cobros. Internamente cada servicio es una actividad (`activities`) ligada a su precio (`extra_services.activity_id`).

## Flujo

1. **Servicios extra → Servicios y precios** (menú lateral): crea el servicio con su nombre, precio para alumnos, precio para externos y modo de cobro: **mensual** (una cuota por mes, como OpenBox) o **por clase** (cada inscripción se cobra).
2. **Horarios:** añade clases eligiendo días de la semana, hora, cantidad de semanas, cupos, duración y profesor. Puedes volver a añadir más horarios; los existentes no se duplican.
3. **Resumen → Inscripciones WhatsApp → Crear mensaje:** elige el servicio en «Actividad», la fecha y sus clases. Copia el mensaje al grupo.
4. **Pegar listas:** pega las respuestas; la web reconoce el servicio por su encabezado y guarda los inscritos.
5. **Asistencia:** la clase aparece con el nombre del servicio para pasar lista.
6. **Pagos → Planilla:** elige el servicio en «Planilla de» y confirma los pagos de los inscritos.

**Inscribir manualmente** permite agregar a alguien que no llegó por WhatsApp, con los mismos controles de cupos y duplicados.

## Datos existentes

La migración `supabase/migrations/20261203_servicios_extra_unificados.sql` crea (o reutiliza) una actividad con el mismo nombre para cada servicio existente, como Recovery, y conserva sus participantes y pagos. Las sesiones antiguas de servicios siguen visibles en Asistencia. Las actividades creadas antes sin precio aparecen como «Sin precio configurado» hasta que se les asigne un precio.
