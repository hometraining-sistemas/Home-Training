# HOME TRAINING · Indicadores definitivos (16)

Actualizado: 10-12-2026. **Reemplaza la lista anterior de 17 indicadores** y lo que digan sobre ellos otros documentos (incluido `diseno-dashboard.md`).

## Cambios respecto de la versión anterior
- La página Indicadores de la aplicación (`views/indicadores.py`) agrega #4 y #16 y corrige el texto del #14.
- Se elimina «Clases promedio por semana (plan Full)» (antes #16).
- «Ingresos por servicio extra» pasa de #17 a **#16**.
- «Asistencias registradas por profesor» (#14) **no se usa para calcular pagos**: los pagos a profesores no se calculan así. Mide la trazabilidad del registro de asistencia.
- Vistas para #1, #4 y #16 creadas en Supabase el 10-12 (`supabase/migrations/20261210_reporting_indicadores_finales.sql`). Los tres ya están en el Data Studio de la cuenta del gimnasio: #1 en la página 1, #4 al final de la página 4 y #16 en la página 5. Fuentes nuevas: «HT alumnos» y «HT renovaciones».

## Lista
| # | Indicador | Fórmula | Fuente | Periodicidad | Decisión que apoya | Página en Data Studio |
|---|---|---|---|---|---|---|
| 1 | Alumnos activos | N.º de alumnos marcados como activos, separados en con y sin plan vigente | `students`, `student_plans` | Diaria | A quién reactivar y a quién marcar como inactivo | 1 |
| 2 | Alumnos con plan vigente | N.º de alumnos con plan activo y vencimiento ≥ hoy | `student_plans` | Diaria | Tamaño de la base con plan al día | 1 |
| 3 | Planes por vencer | Planes vigentes que vencen en 7 y 14 días | `student_plans` | Diaria | A quién contactar para renovar | 4 |
| 4 | Tasa de renovación | Planes renovados a más tardar 7 días después de vencer ÷ planes vencidos en el mes | `student_plans` | Mensual | Si la retención mejora o empeora | 4 |
| 5 | Alumnos en riesgo | Alumnos con plan vigente y más de 14 días sin asistir | `attendance`, `student_plans` | Diaria | A quién contactar antes de que abandone | 1 y 4 |
| 6 | Ocupación de cupos | Inscritos ÷ cupos | `enrollments`, `block_sessions` | Semanal | Si sobran o faltan cupos | 1 y 2 |
| 7 | Mapa de ocupación día × bloque | Ocupación por día de la semana y bloque | `enrollments`, `block_sessions` | Mensual | Qué horarios abrir, reforzar o cerrar | 2 |
| 8 | Asistencia efectiva | Presentes ÷ inscritos | `attendance`, `enrollments` | Semanal | Calidad de la reserva | 1 y 3 |
| 9 | Inscritos que no llegaron | Inscritos − presentes | `attendance`, `enrollments` | Semanal | Política de cancelación y recordatorios | 3 |
| 10 | Asistencia por día y bloque | Presentes agrupados por fecha y bloque | `attendance` | Diaria | Seguimiento operativo | 1 y 3 |
| 11 | Ingresos mensuales | Suma de pagos con estado pagado, por mes | `payments` | Mensual | Salud financiera | 1 y 5 |
| 12 | Por cobrar | Suma de pagos pendientes | `payments` | Diaria | Gestión de cobranza | 1 y 5 |
| 13 | Clases por usar | Σ (clases del plan − clases usadas), planes vigentes con cupo | `student_plans` | Mensual | Carga de servicio comprometida | 4 |
| 14 | Asistencias registradas por profesor | N.º de asistencias registradas por cada profesor en el período | `attendance` | Mensual | Trazabilidad: quién registra la asistencia y si el registro se usa de forma pareja | 6 |
| 15 | Alumnos sobre el límite semanal | Alumnos del plan «12 Sesiones» con más de 3 reservas en una semana | `enrollments`, `student_plans` | Semanal | Hacer cumplir las condiciones del plan | 4 |
| 16 | Ingresos por servicio extra | Suma de pagos pagados, por servicio | `payments`, `extra_services` | Mensual | Qué servicios extra conviene mantener o promover | 5 |

## Criterios del indicador 4
- Cuenta como renovación un plan nuevo del **mismo tipo** (Open Box o Personalizado), iniciado antes del vencimiento o hasta 7 días después.
- Un plan entra al cálculo solo cuando ya pasaron esos 7 días. Los planes anulados no cuentan.
- Resultados al 10-12-2026 (renovados / vencidos): febrero 66,1 %, marzo 69,1 %, abril 73,2 %, mayo 80,8 %, junio 73,8 %, julio 50,9 %, agosto 43,2 %, septiembre 31,0 %, octubre 4,5 %. Enero tiene solo 2 vencimientos.
- **Precaución:** los planes iniciados bajan de 48 en julio a 34, 21, 13 y 1 en los meses siguientes. Hay que confirmar con el dueño si es una baja real o si el Excel estaba incompleto. Mientras tanto, el período más confiable es febrero a junio (72,5 % en conjunto).

## Límites de los datos
- Planes y pagos: datos reales de enero a octubre de 2026, más los datos de demostración.
- Asistencias e inscripciones: el Excel no las traía; lo que se ve en #5 a #10, #14 y #15 depende de datos de demostración hasta que el gimnasio use el sistema.
- #1: hay 132 alumnos marcados como activos, pero solo 8 tienen plan vigente (incluye datos de demostración). Los importados quedaron todos activos; el administrador debe revisar los estados.
- #6: la ocupación se ve baja (cerca de 9 % entre agosto y mediados de diciembre) porque hay muchas sesiones creadas sin inscritos registrados. No describe la ocupación real del gimnasio hasta que se use el sistema.
- #12: la tarjeta «Por cobrar» respeta el filtro de fechas del informe (28 días), por lo que no suma deudas más antiguas.
- #16: hay 4 pagos registrados (Box y Recovery) en noviembre y diciembre; confirmar si son reales o de prueba.
