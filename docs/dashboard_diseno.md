# Diseño del dashboard en Data Studio (Looker Studio)

Informe: **HOME TRAINING – Panel de gestión**. Se alimenta del esquema `reporting` de Supabase (códigos anónimos, sin nombres ni contactos).
Cada gráfico indica qué decisión apoya y qué indicador de `docs/indicadores.md` cubre (# entre paréntesis).

## 0. Preparación (una sola vez)

### 0.1 Fuentes de datos (7)
| Nombre en el informe | Consulta personalizada | Campos |
|---|---|---|
| HT sesiones | `select * from reporting.sesiones` | fecha, dia_semana, bloque, hora_inicio, cupos, inscritos, presentes, **franja** |
| HT asistencia | `select * from reporting.asistencia` | fecha_registro, fecha_clase, bloque, alumno_anonimo, profesor |
| HT pagos | `select * from reporting.pagos` | fecha, monto, estado (`paid` / `pending`), metodo, plan, origen |
| HT planes | `select * from reporting.planes` | alumno_anonimo, plan, inicio, vencimiento, clases_total, clases_usadas, estado, vigente |
| HT Alumnos_Riesgo | `select * from reporting.alumnos_riesgo` | alumno_anonimo, plan, vencimiento, dias_sin_asistir |
| **HT limite semanal** (nueva) | `select * from reporting.limite_semanal` | alumno_anonimo, semana, plan, reservas, limite, exceso |

**Después de los cambios del 02-11:** en *Recurso → Administrar fuentes de datos agregadas* entra a **HT sesiones** y pulsa **Actualizar los campos** (aparece `franja`). Luego agrega **HT limite semanal** con *Agregar datos → PostgreSQL*.

### 0.2 Tema (para que combine con la app)
*Tema y diseño → Personalizar*: fondo del informe `#0f1010`; fondo de gráficos `#1a1c1d` con borde `#2c2f31` y esquinas redondeadas; texto `#ffffff` y secundario `#9ba3a6`; color principal `#d0ff00`; alertas `#f59e0b` (ámbar) y `#ef4444` (rojo); positivo `#10b981`. Fuente: Inter (o Roboto si no está).

### 0.3 Campos calculados (crear en la fuente indicada; *Añadir un campo*)
| Fuente | Nombre | Fórmula | Tipo |
|---|---|---|---|
| HT sesiones | Día | `CASE WHEN dia_semana = 1 THEN "1 Lun" WHEN dia_semana = 2 THEN "2 Mar" WHEN dia_semana = 3 THEN "3 Mié" WHEN dia_semana = 4 THEN "4 Jue" WHEN dia_semana = 5 THEN "5 Vie" WHEN dia_semana = 6 THEN "6 Sáb" ELSE "7 Dom" END` | Texto |
| HT sesiones | Ocupación % | `SUM(inscritos) / SUM(cupos)` | Porcentaje |
| HT sesiones | Asistencia efectiva % | `SUM(presentes) / SUM(inscritos)` | Porcentaje |
| HT sesiones | Inscritos que no llegaron | `SUM(inscritos) - SUM(presentes)` | Número |
| HT sesiones | Cupos libres | `SUM(cupos) - SUM(inscritos)` | Número |
| HT pagos | Monto pagado | `SUM(CASE WHEN estado = "paid" THEN monto ELSE 0 END)` | Moneda (CLP) |
| HT pagos | Por cobrar | `SUM(CASE WHEN estado = "pending" THEN monto ELSE 0 END)` | Moneda (CLP) |
| HT pagos | Mes | `TODATE(fecha, "%Y-%m-%d", "%Y%m")` (o usar fecha con granularidad *Año-mes*) | Fecha |
| HT planes | Días para vencer | `DATE_DIFF(vencimiento, TODAY())` | Número |
| HT planes | Clases restantes | `clases_total - clases_usadas` | Número |
| HT planes | Tipo de cupo | `CASE WHEN clases_total IS NULL THEN "Ilimitado" ELSE "Con cupo" END` | Texto |
| HT Alumnos_Riesgo | Tramo de inactividad | `CASE WHEN dias_sin_asistir IS NULL THEN "Nunca asistió" WHEN dias_sin_asistir <= 21 THEN "15–21 días" WHEN dias_sin_asistir <= 30 THEN "22–30 días" ELSE "Más de 30 días" END` | Texto |

### 0.4 Controles de todo el informe (arriba de cada página; *Agrupar → Aplicar a todo el informe*)
- **Rango de fechas** (por defecto: *Últimos 28 días*). Importante: las sesiones ya están generadas hacia el futuro; este rango (que termina hoy) evita contar clases que aún no ocurren.
- Lista desplegable **Bloque** y lista desplegable **Franja** (peak / no peak).

---

## Página 1 · Resumen general
Objetivo: ver en 10 segundos cómo va el gimnasio.

| Gráfico | Tipo | Fuente | Métrica / dimensión | Notas |
|---|---|---|---|---|
| Alumnos con plan vigente (#2) | Tarjeta | HT planes | `Recuento distinto de alumno_anonimo` | Filtro: `vigente = true` |
| Ocupación de cupos (#6) | Tarjeta | HT sesiones | Ocupación % | |
| Asistencia efectiva (#8) | Tarjeta | HT sesiones | Asistencia efectiva % | |
| Ingresos del mes (#11) | Tarjeta | HT pagos | Monto pagado | Rango: *Este mes* |
| Por cobrar (#12) | Tarjeta | HT pagos | Por cobrar | Color ámbar |
| Alumnos en riesgo (#5) | Tarjeta | HT Alumnos_Riesgo | `Recuento de alumno_anonimo` | Color rojo |
| Asistencia diaria | Serie temporal | HT sesiones | Dimensión `fecha`; métricas `presentes` e `inscritos` | Dos líneas |
| Ocupación por bloque | Barras horizontales | HT sesiones | Dimensión `bloque`; métrica Ocupación % | Orden: bloque |

## Página 2 · Ocupación y horarios
Decisión: qué horarios reforzar, reducir o cerrar; evaluar los horarios peak / no peak.

| Gráfico | Tipo | Fuente | Configuración |
|---|---|---|---|
| Mapa de ocupación día × bloque (#7) | Tabla dinámica con mapa de calor | HT sesiones | Filas: `bloque`; columnas: `Día`; métrica: Ocupación % |
| Ocupación peak vs no peak | Barras | HT sesiones | Dimensión `franja`; métrica Ocupación % |
| Cupos libres por bloque | Barras | HT sesiones | Dimensión `bloque`; métrica Cupos libres |
| Evolución semanal de la ocupación (#6) | Serie temporal | HT sesiones | `fecha` (granularidad semana); Ocupación % |
| Bloques con baja ocupación | Tabla | HT sesiones | Dimensiones `bloque`, `Día`, `hora_inicio`; métrica Ocupación %; filtro: Ocupación % < 50 %; orden ascendente |

## Página 3 · Asistencia
Decisión: calidad de la reserva y política de cancelación y recordatorios.

| Gráfico | Tipo | Fuente | Configuración |
|---|---|---|---|
| Inscritos vs presentes (#8) | Serie temporal | HT sesiones | `fecha` (semana); `inscritos`, `presentes` |
| Inscritos que no llegaron (#9) | Tarjeta | HT sesiones | Inscritos que no llegaron |
| Asistencia efectiva por bloque (#10) | Barras | HT sesiones | `bloque`; Asistencia efectiva % |
| Asistencia por día de la semana (#10) | Columnas | HT sesiones | `Día`; `presentes` |
| Clases pasadas sin asistencia registrada | Tarjeta | HT sesiones | Recuento de sesiones con `inscritos > 0` y `presentes = 0` (filtro de gráfico) | Detecta listas sin pasar |

## Página 4 · Retención de alumnos
Decisión: a quién contactar antes de que abandone o venza.

| Gráfico | Tipo | Fuente | Configuración |
|---|---|---|---|
| Alumnos en riesgo (#5) | Tabla | HT Alumnos_Riesgo | `alumno_anonimo`, `plan`, `dias_sin_asistir`, `vencimiento`; orden por `dias_sin_asistir` descendente. *Nota:* el código anónimo se traduce a nombre en la app (Alumnos). |
| Riesgo por tramo | Anillo | HT Alumnos_Riesgo | `Tramo de inactividad`; recuento |
| Planes por vencer en 14 días (#3) | Tabla | HT planes | `alumno_anonimo`, `plan`, `vencimiento`, `Clases restantes`; filtro `vigente = true` y `Días para vencer` entre 0 y 14; orden por vencimiento |
| Planes por vencer | Tarjetas (7 y 14 días) | HT planes | Recuento con los filtros anteriores |
| Clases por usar (#13) | Tarjeta | HT planes | Suma de `Clases restantes`; filtro `Tipo de cupo = Con cupo` y `vigente = true` |
| Planes vigentes por tipo | Anillo | HT planes | `plan`; recuento distinto de alumnos; filtro `vigente = true` |
| Límite semanal superado (#15) | Tabla | HT limite semanal | `semana`, `alumno_anonimo`, `plan`, `reservas`, `limite`, `exceso`; orden por `semana` descendente. Muestra el aviso del plan «12 Sesiones». |

## Página 5 · Finanzas
Decisión: salud financiera y cobranza.

| Gráfico | Tipo | Fuente | Configuración |
|---|---|---|---|
| Ingresos por mes (#11) | Columnas | HT pagos | `Mes`; Monto pagado |
| Pagado vs por cobrar | Columnas apiladas | HT pagos | `Mes`; Monto pagado + Por cobrar |
| Ingresos por plan | Barras | HT pagos | `plan`; Monto pagado; orden descendente |
| Por cobrar (#12) | Tarjeta | HT pagos | Por cobrar |
| Pagos pendientes | Tabla | HT pagos | `fecha`, `plan`, `monto`, `metodo`; filtro `estado = pending`; orden por `fecha` ascendente (los más antiguos arriba) |
| Origen de los ingresos (#17) | Anillo | HT pagos | `origen`; Monto pagado (hoy solo existe «plan»; mostrará también servicios extra cuando haya pagos de ese tipo) |

## Página 6 · Profesores
Decisión: base para el pago a profesores (quién pasó cada lista).

| Gráfico | Tipo | Fuente | Configuración |
|---|---|---|---|
| Asistencias registradas por profesor (#14) | Barras | HT asistencia | `profesor`; recuento de `alumno_anonimo` |
| Asistencias por profesor y mes | Tabla dinámica | HT asistencia | Filas `profesor`; columnas `fecha_clase` (año-mes); recuento |
| Clases pasadas por bloque y profesor | Tabla | HT asistencia | `bloque`, `profesor`; recuento de `fecha_clase` distinta |

---

## Indicadores que quedan fuera por ahora
- **Tasa de renovación (#4):** requiere comparar el plan que vence con el siguiente plan del mismo alumno. Se puede agregar una vista `reporting.renovaciones` después del Hito Intermedio.
- **Promedio de clases por semana del plan Full (#16):** posible con una combinación de datos (*Combinar*) entre HT planes y HT asistencia por `alumno_anonimo`; se deja para el Hito Final.
- **Ingresos por servicio extra (#17):** el gráfico del origen ya queda listo; los datos aparecerán cuando se registren pagos de servicios.

## Orden de trabajo sugerido (1 a 2 horas)
1. Actualizar los campos de HT sesiones y agregar HT limite semanal (0.1).
2. Aplicar el tema (0.2) y crear los campos calculados (0.3).
3. Crear los controles globales (0.4).
4. Construir las páginas en este orden: 1, 2, 4, 5, 3, 6.
5. Revisar con los datos de demostración y tomar capturas para la presentación del 9 de noviembre.
6. Copiar el enlace del informe a `DASHBOARD_URL` (ya hecho) y compartir el informe con el administrador del gimnasio por correo.
