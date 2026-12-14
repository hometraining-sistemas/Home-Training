# HOME TRAINING · Ruta de desarrollo (documento para retomar el trabajo)

Última actualización: 02-11-2026. **Hito Intermedio (25 %): lunes 9 de noviembre de 2026.**
Objetivo: que la web se vea como el Figma y tenga todas las funciones acordadas.

> Cómo usar este documento: leer «0. Contexto», revisar «3. Pasos» y continuar con el primer paso que no esté marcado como hecho.
> Al terminar cada paso, marcarlo con `[x]` y anotar la fecha en «5. Registro de avance».

---

## 0. Contexto mínimo para retomar

- **Proyecto:** panel de gestión web del gimnasio HOME TRAINING (Antofagasta). Curso Integrador Transversal 2026. Usuarios: administrador y profesores. Los alumnos **no** usan el sistema.
- **Figma:** https://www.figma.com/design/PPqZ50WX6qIxpz4AhxNdsm/Home-Training-WEB---Panel-de-Gesti%C3%B3n--propuesta- (archivo `PPqZ50WX6qIxpz4AhxNdsm`, página «Panel de gestión web», 30 pantallas de 1440×900).
- **Repositorio:** `karlamirandavergara1/Home-Training`, rama `main`, archivo principal `app.py`. Carpeta en el PC de Diego: `C:\Home-Trainning\Home-Training`. Diego ejecuta `git add .`, `git commit`, `git push`; Streamlit Cloud se actualiza solo.
- **Supabase:** proyecto `hometraining-dev` (ref `fbfjvspkbmpvjfdegans`, región sa-east-1). La app usa la clave *publishable* y la sesión del usuario (nunca `service_role`). Seguridad por filas (RLS) en todas las tablas.
- **Data Studio:** conexión PostgreSQL por Session pooler (`aws-1-sa-east-1.pooler.supabase.com:5432`), usuario `datastudio.fbfjvspkbmpvjfdegans`, solo lectura sobre el esquema `reporting`. Informe «HOME TRAINING – Panel de gestión» creado; fuentes agregadas: HT sesiones, HT asistencia, HT pagos, HT planes. **Falta agregar `reporting.alumnos_riesgo`** (ya corregida en la base de datos el 02-11).
- **Datos de demostración** cargados el 02-11 (alumnos `demo_01`…`demo_12`). Se borran con `supabase/demo_limpiar.sql` antes de la entrega al gimnasio.
- **Preferencia de Diego:** español claro y estándar, sin jerga ni modismos.
- **Cómo entregar archivos al PC de Diego (para Claude):** editar en `/mnt/user-data/outputs/repo/…` y copiar con `device_commit_files` a `C:\Home-Trainning\Home-Training\…`; después avisar a Diego que haga commit y push.
- **Pruebas antes de entregar:** `python -m pytest tests` y pruebas de humo con `streamlit.testing.v1.AppTest` (con un cliente simulado de Supabase), como se hizo para las 12 páginas.

### Reglas de negocio ya decididas (no volver a preguntar)
- Open Box: la clase se descuenta cuando el alumno se inscribe por la lista de WhatsApp; si cancela a tiempo, se devuelve. Plazos: bloques de mañana hasta el día anterior 19:00; bloques de tarde hasta el mismo día 11:00 (editable); personalizado hasta el día anterior 19:00 (el administrador decide cada caso).
- Las clases personalizadas las agrega el administrador. Cualquier profesor puede pasar asistencia de todas las clases; queda registrado quién la pasó (para el pago a profesores).
- Plan «12 Sesiones»: el límite semanal es solo una advertencia en el dashboard.
- Los profesores no ven teléfono, correo, pagos ni registro de cambios.
- Las sesiones por fecha se generan automáticamente solo para Open Box.
- Pagos manuales (pagado, pendiente, anulado). Sin pagos en línea. Se usan planes gratuitos de las herramientas; cualquier costo lo decide el dueño.
- Horarios peak / no peak editables por el administrador (pestaña en Bloques).
- Los datos de contacto del gimnasio no importan (los alumnos no usan el sistema).

### Diseño (valores tomados del Figma)
| Elemento | Valor |
|---|---|
| Fondo | `#0f1010` |
| Tarjeta | `#1a1c1d`, borde `#2c2f31`, radio 14 px |
| Texto secundario | `#9ba3a6` |
| Acento | `#d0ff00` (texto sobre acento: `#1a1c1d`) |
| Fondo de acento / ítem activo | `#252f0d` (borde `#3a4a10`) |
| Alerta ámbar | texto `#f59e0b`, fondo `#2d2210` |
| Alerta roja | texto `#ef4444`, fondo `#2d1416` |
| Positivo | `#10b981` |
| Barra de progreso (fondo) | `#242729`, alto 6 px |
| Tipografía | Inter (títulos 28 px bold; KPI 32 px bold; cuerpo 14 px) |
| Botones / campos | radio 10 px |
| Barra lateral | ancho 240 px, ítem activo con fondo `#252f0d` y texto `#d0ff00` |
| Pantalla de ingreso | panel izquierdo `#131606` (marca) y panel derecho con tarjeta de 420 px, radio 16 px |

Los estilos y componentes están en `lib/ui.py` (`inject_css`, `page_header`, `kpi_row`, `bloque_row`, `alerta_row`, `card`).

---

## 1. Mapa Figma → aplicación (estado al 02-11-2026)

Leyenda: ✅ existe y funciona · 🎨 existe, falta ajustar al Figma · 🔧 falta una función · ⛔ no existe.

| # | Pantalla del Figma | Página / archivo de la app | Estado | Qué falta |
|---|---|---|---|---|
| 1 | Inicio de sesión (roles) | `lib/auth.py` → `login_screen` | ✅ | Diseño de dos paneles hecho. Falta el enlace «¿Olvidaste tu contraseña?» (restablecer por correo). |
| 2 | Resumen | `views/resumen.py` | ✅ | Hecho. Para activar el botón «Abrir dashboard», agregar `DASHBOARD_URL = "https://…"` en los secretos de Streamlit Cloud. |
| 3 | Alumnos | `views/alumnos.py` | 🎨 | Tabla con avatar, plan, estado e insignias; buscador y filtros como en el Figma. |
| 4 | Nuevo alumno | `views/alumnos.py` (expander) | 🎨 | Pasarlo a diálogo (`st.dialog`). |
| 5 | Profesores | `views/profesores.py` | 🎨 | Tarjetas/lista como en el Figma. |
| 6 | Agregar profesor (diálogo) | — | ⛔ | Hoy la cuenta se crea a mano en Supabase. Opción: función Edge `crear-profesor` (verifica que quien llama sea administrador y usa la clave de servicio dentro de la función). Requiere decisión (ver «4»). |
| 7 | Bloques y horarios / Nuevo bloque | `views/bloques.py` | 🎨 | Tarjetas por bloque; «Nuevo bloque» como diálogo. Peak/no peak ya existe (pestaña). |
| 8 | Inscripciones (bloques) | `views/inscripciones.py` | 🎨 | Lista de inscritos por sesión como en el Figma. |
| 9 | Inscripciones (personalizadas) | `views/personalizadas.py` | 🎨 | Agenda y estado como en el Figma. |
| 10 | Registro de asistencia (administrador) | `views/asistencia.py` | 🎨 | Vista por sesión con quién la registró. |
| 11 | Pegar lista de WhatsApp (diálogo) | `views/inscripciones.py` | 🔧 | **Ajustar el lector al mensaje real** (pendiente de Diego). |
| 11b | Lista repetida y no encontrados | `views/inscripciones.py` | 🔧 | Mostrar solo los nombres nuevos; aviso de ya agregados; no encontrados → corregir, crear alumno o agregar a mano. Revisar contra el Figma. |
| 12 | Copiar formato de lista (diálogo) | `views/inscripciones.py` | ✅🎨 | Existe el mensaje para el día siguiente (`build_message`); falta el diálogo y el botón copiar. |
| 12b | Mis clases (profesor) | — | ⛔ | Pantalla de inicio del profesor con sus clases del día (Open Box y personalizadas). |
| 13 | Pasar asistencia (bloque) | `views/asistencia.py` | 🎨 | Lista con casillas grandes, apta para celular. |
| 14 | Agregar alumno en sitio (diálogo) | `views/asistencia.py` | ✅🎨 | Existe; pasarlo a diálogo. |
| 15 | Pasar asistencia (personalizada) | `views/personalizadas.py` | 🎨 | Ajustar al Figma. |
| 16 | Ficha del alumno | `views/alumnos.py` | 🎨 | Cabecera con avatar, plan vigente, clases restantes, historial y pagos como en el Figma. |
| 17 | Planes (catálogo) | `views/planes_pagos.py` | 🔧 | Hoy solo se asignan planes. Falta ver el catálogo completo (50 planes) y editar precios y estado. |
| 18 | Nuevo plan (diálogo) | — | ⛔ | Crear plan del catálogo (nombre, categoría, clases Open Box / personalizadas, vigencia, precio). |
| 19 | Pagos | `views/planes_pagos.py` | 🔧 | Pantalla propia con filtros (pagado, pendiente, anulado) y totales. |
| 20 | Registrar pago (diálogo) | `views/planes_pagos.py` | ✅🎨 | Existe; pasarlo a diálogo. |
| 21 | Renovar plan (diálogo) | — | ⛔ | Renovar con un clic: copia el plan anterior, nueva fecha de inicio, pago pendiente. |
| 22 | Servicios extra | `views/servicios.py` | 🎨 | Tarjetas por servicio. |
| 23 | Detalle de servicio extra | `views/servicios.py` | 🔧 | Participantes (alumnos y externos), pagos y asistencia por servicio. |
| 24 | Nuevo servicio extra (diálogo) | `views/servicios.py` | ✅🎨 | Existe; pasarlo a diálogo. |
| 25 | Indicadores de gestión | `views/indicadores.py` | 🎨 | Tarjetas KPI y gráficos (17 indicadores de `docs/indicadores.md`); incluir aviso del límite semanal de «12 Sesiones». |
| 26 | Registro de cambios | `views/registro.py` | 🎨 | Línea de tiempo con filtros. |
| 27 | Exportar a Excel (diálogo) | `views/exportar.py` | 🎨 | Selección de tablas y rango de fechas como en el Figma. |
| 28 | Crear alumno nuevo (desde asistencia) | `views/asistencia.py` | ✅🎨 | Existe; pasarlo a diálogo. |

### Funciones de los requisitos que aún no tienen pantalla
- ~~Cancelar o reagendar una inscripción~~ ✅ hecho en B5.
- **Alerta de plan agotado o vencido** al inscribir (que el administrador vea el aviso antes de confirmar).
- **Alumno sin plan activo** al pasar asistencia (aviso).
- **Restablecer contraseña** desde el ingreso.
- **Versión para celular** revisada pantalla por pantalla (especialmente «Pasar asistencia»).

---

## 2. Piezas técnicas

- Estilos y componentes: `lib/ui.py`. Se activan con `inject_css()` una sola vez en `app.py`, antes de la navegación.
- Íconos del menú: usar íconos Material (`:material/dashboard:`, `:material/group:`, etc.) en lugar de emojis.
- Diálogos del Figma: usar `@st.dialog("Título")` de Streamlit.
- Tarjetas con HTML: construir el texto HTML **sin sangría ni líneas en blanco** (Markdown lo interpretaría como código) y escapar siempre los datos con `html.escape`.
- Cada página debe funcionar con el rol profesor sin errores (RLS devuelve menos datos).
- Datos personales: nunca mostrar teléfono/correo al profesor; en HTML escapar nombres.

---

### Regla de navegación (pedida por Diego, 02-11)
Toda pantalla a la que se llega desde otra debe tener una flecha para **volver atrás**:
- **Entre páginas:** botón «Volver a …» arriba (ya hecho en `app.py`; aparece cuando hay una página anterior).
- **Dentro de una página** (por ejemplo, la ficha de un alumno o el detalle de un servicio): botón «← Volver al listado» al inicio de la vista de detalle.
- Los diálogos (ventanas emergentes) ya se cierran con la X y con un botón «Cancelar».

## 3. Pasos (en este orden)

### Fase A · Base visual (lunes 2 y martes 3 de noviembre)
- [x] **A1. Estilos globales y menú.** *(hecho 02-11)* Activar `lib/ui.py` en `app.py`; íconos Material; barra lateral con el aspecto del Figma; botones y campos. *Listo cuando:* todas las páginas se ven con el tema del Figma sin romperse.
- [x] **A2. Pantalla de ingreso** *(hecho 02-11)* de dos paneles (marca + tarjeta). *Listo cuando:* se ve como el Figma en escritorio y se apila en celular.
- [x] **A3. Resumen** *(hecho 02-11)* igual al Figma, con datos reales (alumnos activos y nuevos del mes, planes por vencer, asistencia del mes, cupos de hoy, bloques de hoy con barra y color por ocupación, lista de planes por vencer, franja de Data Studio con enlace configurable).
- [x] **A4. Prueba de humo** (AppTest) de las 12 páginas y revisión visual en escritorio y celular de Ingreso y Resumen *(hecho 02-11; las demás páginas se revisan al rediseñarlas)*.

### Fase B · Pantallas principales (miércoles 4 y jueves 5)
- [x] **B1. Alumnos + ficha + «Nuevo alumno»** *(hecho 02-11)* listado con avatar, plan, sesiones restantes con barra, vigencia, estado, «Pago pendiente», buscador y filtros; ficha con plan actual, asistencia reciente, datos, pagos y servicios; diálogos Nuevo alumno (con plan y pago opcionales), Editar datos, Renovar plan y Registrar pago; flecha «Volver al listado». Lógica compartida en `lib/planes.py`.
- [ ] **B2. Inscripciones WhatsApp**: diálogos de pegar lista, lista repetida / no encontrados y copiar formato. *Bloqueado parcialmente hasta tener el mensaje real* (ver «4»).
- [x] **B3. Asistencia** (02-11-2026): «Registro de asistencia» (administrador: filtros, tabla, resumen por profesor, exportar planilla), «Pasar asistencia» con Asistió / No asistió (open box y personalizada), diálogo «Agregar alumno que no se anotó» con «Crear alumno nuevo», vista de celular.
- [~] **B4. Mis clases (profesor)**: lista del día ya hecha dentro de B3 (pantalla de inicio del profesor). Falta «Historial» del profesor.
- [x] **B5. Cancelar / reagendar inscripción** (02-11-2026, pestaña «Inscritos del día» en Inscripciones WhatsApp) (botón del administrador, con aviso si está fuera de plazo y opción de devolver o no la clase).

### Fase C · Planes, pagos y servicios (viernes 6)
- [ ] **C1. Catálogo de planes** + «Nuevo plan» (diálogo) + editar precio/estado.
- [ ] **C2. Pagos** (pantalla con filtros) + «Registrar pago» (diálogo).
- [ ] **C3. Renovar plan** (diálogo).
- [ ] **C4. Servicios extra**: tarjetas, detalle con participantes y pagos, «Nuevo servicio» (diálogo).
- [ ] **C5. Bloques y horarios**: tarjetas, «Nuevo bloque» (diálogo), peak/no peak.

### Fase D · Indicadores y cierre (sábado 7 y domingo 8)
- [ ] **D1. Indicadores** con tarjetas y gráficos (incluye aviso del límite semanal de «12 Sesiones»).
- [ ] **D2. Registro de cambios** y **Exportar a Excel** como en el Figma.
- [ ] **D3. Profesores**: lista como en el Figma y, si se decide, «Agregar profesor» con función Edge.
- [ ] **D4. Dashboard de Data Studio**: agregar la fuente `alumnos_riesgo`, actualizar campos y construir las páginas (ver `docs/data_studio.md` e `docs/indicadores.md`).
- [ ] **D5. Revisión final**: pruebas, README, manual de usuario, capturas con datos ficticios.

### Fase E · Documentación del Hito Intermedio (en paralelo, entrega lunes 9)
- [ ] **E1. BPMN** situación actual y propuesta: validar el borrador (`docs/bpmn_borrador.md`) con el administrador del gimnasio.
- [ ] **E2. Bitácora A+S** actualizada (Diego y el equipo).
- [ ] **E3. Brechas, riesgos y plan de cierre** (lista con tareas críticas; Claude puede redactarla).
- [ ] **E4. Capturas y evidencias** de Supabase, Streamlit y Figma para la presentación.

### Fase F · Después del hito (hacia el Hito Final, 50 %)
- [ ] Informe PDF (Carta, Times New Roman 12, APA 7) y manual de usuario PDF.
- [ ] Acta de entrega y conformidad con el gimnasio.
- [ ] Traspaso de cuentas al dueño (`docs/traspaso.md`), cambiar contraseñas, desactivar registros públicos en Supabase Auth, borrar datos de demostración.

---

## 4. Información pendiente (necesita a una persona)

| Pendiente | Quién | Efecto |
|---|---|---|
| Mensaje real de la lista de WhatsApp (copiar y pegar un ejemplo, con nombres cambiados) | Diego | Ajustar el lector (`lib/whatsapp.py`) |
| Clases al mes de los planes Estudiante de varios meses (se asumieron 12) | Dueño | Catálogo de planes |
| Cuántas clases Open Box incluyen los planes personalizados HT (hoy 0) | Dueño | Catálogo de planes |
| Precio de parejas: se asumió total para dos personas | Dueño | Cobro al asignar |
| Decisión: crear profesores desde la app (función Edge) o manualmente en Supabase | Equipo | Pantalla 6 |
| Contraseña del administrador (se escribió en el chat): cambiarla | Diego | Seguridad |
| Desactivar registros públicos en Supabase Auth | Diego | Seguridad |
| Validar BPMN con el administrador | Diego | Hito |
| Enlace del dashboard de Data Studio para la franja del Resumen | Diego | Resumen |

---

## 5. Registro de avance

- 02-11-2026: datos de demostración cargados; vista `reporting.alumnos_riesgo` corregida; fuentes de Data Studio conectadas (4 de 5). Revisadas las 30 pantallas del Figma (se obtuvieron los valores de diseño de Resumen e Ingreso). Creado `lib/ui.py` (estilos y componentes). Documento creado.
- 02-11-2026 (tarde): **Fase A completa.** Estilos globales (`lib/ui.py`), menú con íconos Material y orden del Figma, ingreso de dos paneles y Resumen con datos reales. Probado con AppTest (12 páginas, roles administrador y profesor) y revisado en capturas de escritorio y celular. Lección: no aplicar la tipografía Inter con `[class*="st-"]` (rompe los íconos); tras cambiar módulos en `lib/`, reiniciar el servidor de pruebas. **Siguiente paso: B1 (Alumnos + ficha + «Nuevo alumno»).**
- 02-11-2026 (noche): app reiniciada y funcionando en Streamlit Cloud. Dashboard: creado `docs/dashboard_diseno.md` (6 páginas, campos y fórmulas); agregadas a `reporting` la columna `franja` (peak / no peak) en `sesiones` y la vista `limite_semanal` (migración `20261102b`). Botón «Volver» entre páginas. Pendiente en Data Studio: actualizar campos de HT sesiones, agregar HT limite semanal y construir las páginas.
- 02-11-2026 (tarde): **B1 completo** (Alumnos, ficha y diálogos). Probado con AppTest (administrador y profesor) y capturas contra el Figma. Dashboard de Data Studio: página 1 armada (tarjetas, asistencia diaria, ocupación por bloque, tema oscuro, selector de período); pool de Supabase subido a 40 por el error de conexiones. **Siguiente: B2 (Inscripciones WhatsApp) cuando haya un mensaje real de la lista; si no, B3 (Asistencia con diálogos y vista de celular).**
- 02-11-2026 (noche): **B3 completo** y B4 en gran parte (`views/asistencia.py`). El profesor ve las clases del día y pasa asistencia; lo ya guardado solo lo corrige el administrador (regla de la base de datos). Probado con AppTest (profesor y administrador) y capturas. **Siguiente: B2 (necesita el mensaje real de WhatsApp) o B5 (cancelar/reagendar inscripción).**
- 02-11-2026 (mediodía): **B5 completo**: pestaña «Inscritos del día» con Cancelar (muestra el plazo y el administrador decide devolver o no la clase) y Reagendar (cancela devolviendo la clase e inscribe en el nuevo bloque). También se corrigió que la pestaña «Mensaje para el día siguiente» no se mostraba mientras no hubiera una lista pegada. **Siguiente: C1 (catálogo de planes) o B2 si llega el mensaje real.**
- 03-11-2026: **Revisión de diseño** de todas las pantallas (escritorio y celular): se quitó el botón «Volver a …» de las páginas del menú (confundía), todos los títulos usan el mismo encabezado con subtítulo, botones de formulario en lima, selectores/fechas/horas con el mismo borde que los campos de texto, avisos con la paleta de la marca, fechas en día/mes/año, días de la semana en español, etiquetas de selección más sobrias y espacio superior en celular para no tapar el título con el logo. Botón para volver a abrir el menú lateral.
- 03-11-2026 (tarde): **Simplificación de la web y tema claro.** Contenido en tema claro con el menú lateral oscuro (el logo se ve bien). Menú reducido a 5 opciones para el administrador (Resumen, Alumnos, Asistencia, Pagos, Horarios) y un desplegable «Más opciones» con el resto; el profesor ve solo 4. En Resumen: botones «Pasar asistencia» e «Inscripciones WhatsApp». Pagos rehecho como planilla mensual (alumno × mes con ✓ / Pend.), pestaña «Por cobrar» con botón Cobrar y «Planes vigentes»; todo con diálogos (Registrar pago, Cobrar, Anular, Agregar clases personalizadas). Excel de asistencia con 3 hojas: detalle por alumno (asistió / no asistió / sin marcar / cancelada, quién registró y cómo se inscribió), resumen por alumno y resumen por clase. Los gráficos de Indicadores se ajustaron a los colores claros. **Pendiente:** el prompt del usuario para mejorar Data Studio; revisar tablas de Profesores y Bloques (siguen con tabla simple).
