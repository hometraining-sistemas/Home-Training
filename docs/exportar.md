# Exportar a Excel

**Más opciones → Exportar a Excel** (solo administrador). Cada exportación queda en el registro de cambios.

## Qué se puede exportar

- **Todo (libro completo):** un solo archivo con una hoja por cada lista de abajo.
- **Alumnos** (opcional: teléfono y correo), **Planes de alumnos**, **Pagos** (planes, servicios extra y externos), **Asistencia OpenBox**, **Inscripciones OpenBox**, **Servicios extra · inscripciones** (con asistencia y cobro por clase), **Servicios extra · clases** (cupos, inscritos y cupos libres), **Clases personalizadas**, **Horarios OpenBox**, **Catálogo de planes**, **Servicios y precios** y **Equipo**.

El rango de fechas se aplica a pagos, asistencia, inscripciones y clases; las listas de alumnos, horarios, planes, servicios y equipo salen completas.

## Formato

Todos los archivos (también el de Asistencia → Registro mensual y los de Profesores) usan `lib/excel_export.py`:

- Encabezados en español, con color, primera fila fija y filtro en cada columna.
- Fechas y horas reales de Excel en hora de Chile (`dd-mm-aaaa`, `hh:mm`): se pueden ordenar y filtrar.
- Montos en pesos (`$35.000`) y estados traducidos (Pagado, Pendiente, Asistió, Sí/No…).
- Las lecturas se hacen por páginas: no hay límite de 1.000 filas.

Pruebas: `tests/test_exports.py`.
