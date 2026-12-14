# Modelo de datos (resumen)

Esquema completo en `supabase/migrations/`. Todas las tablas tienen seguridad por filas (RLS) y registro automático de cambios (`audit_log`).

```mermaid
erDiagram
  profiles ||--o{ blocks : "dicta"
  profiles ||--o{ attendance : "registra"
  students ||--o| student_contacts : "contacto (solo admin)"
  students ||--o{ student_plans : "contrata"
  plans ||--o{ student_plans : "origen"
  student_plans ||--o{ payments : "se paga"
  students ||--o{ enrollments : "reserva"
  student_plans ||--o{ enrollments : "descuenta"
  blocks ||--o{ block_sessions : "genera por fecha"
  block_sessions ||--o{ enrollments : "tiene"
  block_sessions ||--o{ attendance : "tiene"
  students ||--o{ attendance : "asiste"
  whatsapp_lists ||--o{ enrollments : "origina"
  personal_sessions ||--o{ personal_session_students : "participantes (máx. 2)"
  students ||--o{ personal_session_students : "alumno o externo"
  extra_services ||--o{ service_participants : "inscritos"
  extra_services ||--o{ service_sessions : "sesiones"
  service_sessions ||--o{ service_attendance : "asistencia"
  service_participants ||--o{ service_attendance : ""
  service_participants ||--o{ payments : "cobro"
```

## Reglas de negocio implementadas en la base
- Un plan con `open_box_total` vacío (NULL) es **ilimitado**.
- Reservar un bloque (lista de WhatsApp) **descuenta** una clase del plan vigente que vence antes; cancelar dentro del plazo del bloque la devuelve.
- El plan vence por fecha (`expires_on`) o al agotarse las clases, lo que ocurra primero.
- Las clases personalizadas se descuentan al marcar asistencia.
- Una clase personalizada admite como máximo 2 personas (alumnos del gimnasio o externos).
- El profesor no puede leer teléfonos, correos ni pagos; toda asistencia queda a nombre de quien la registra.
- `audit_log` solo admite inserciones: no se puede modificar ni borrar.
