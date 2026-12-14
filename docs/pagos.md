# Pagos

Sección disponible para administradores y adaptada a PC, tablet y celular.

## Uso

- **Por cobrar:** pendientes de cualquier fecha, ordenados del más antiguo al más reciente. Permite buscar por nombre, apodo o concepto y filtrar planes, servicios u otros pagos. Cada página muestra hasta diez cobros.
- **Registrar pago:** al seleccionar un alumno con deudas, ofrece primero cobrar un pendiente existente. «Nuevo plan y pago» asigna un plan y registra su pago o deuda en una sola operación. Los importes y la vigencia parten del catálogo y pueden ajustarse antes de guardar.
- **Cobrar:** requiere seleccionar la forma de pago. Permite registrar una fecha pasada; no acepta fechas futuras. Repetir la confirmación conserva el cobro original.
- **Historial:** consulta por año, mes, persona y estado; incluye anulados. «Acciones» permite ver el detalle o anular con motivo. Anular un pago conserva el registro y no cancela el plan ni sus sesiones.
- **Resumen anual:** muestra movimientos por persona y mes. Verde significa que hubo pagos, amarillo que existen pendientes; un mes puede tener ambos. No certifica que esté cubierta toda la mensualidad. El total cobrado excluye anulados. La tabla se desliza horizontalmente en pantallas pequeñas.
- **Planes:** filtra vigentes, próximos a vencer, programados, agotados y vencidos. Sus acciones permiten abrir la ficha del alumno, asignar/renovar un plan y agregar clases personalizadas a un plan vigente. El cobro de clases adicionales se registra por separado.

Los indicadores superiores corresponden al mes actual y a todos los pendientes, aunque se consulte otro período. Las fechas se interpretan en `America/Santiago`. Los participantes externos de servicios aparecen con su nombre y conservan identidades separadas.

## Actualización de Supabase

Antes de usar las nuevas operaciones, ejecutar completo en SQL Editor, con rol `postgres`:

`supabase/migrations/20261112c_pagos_atomicos.sql`

Agrega un identificador opcional de operación y cuatro funciones, sin cambiar los pagos, precios ni sesiones existentes. Las funciones requieren un administrador autenticado y respetan RLS. Plan y pago se guardan en una transacción; los cobros y anulaciones bloquean el registro durante la actualización para evitar cambios simultáneos contradictorios.

## Validación

`tests/test_payments.py` cubre consultas, límites de fecha de Chile, resúmenes, personas externas y formularios. `tests/sql/payments.sql` comprueba transacciones, reintentos, permisos, cobro único, anulación y ajuste de clases sobre una base de pruebas aislada. Nunca ejecutar estas pruebas SQL contra la base de producción.

## Planilla rápida

La vista principal **Planilla** muestra todos los alumnos activos y el plan/valor acordado junto a su nombre. En PC permite recorrer el año; en celular presenta un mes con flechas. Puedes seleccionar casillas de varios alumnos y meses, incluso después de filtrar o cambiar de página. La barra inferior suma los importes seleccionados.

**Registrar pagos** abre una revisión con forma de pago general, fecha, importes individuales y excepciones de método. Los meses sin cobro crean el plan correspondiente; los pendientes cobran el registro existente. Para planes consecutivos, se propone iniciar después del vencimiento anterior. Los meses completamente cubiertos por un plan largo aparecen como «Incluido». Un mes con varios pendientes abre el detalle para cobrar cada concepto por separado; también permanece disponible en Por cobrar.

Pulsa el nombre para editar el plan y valor de futuros cobros. Esto no modifica cuotas ya generadas, pagos ni sesiones existentes. La actualización toma como acuerdo inicial el último plan asignado y su importe registrado; los alumnos sin antecedentes requieren configurar su acuerdo.

La planilla agrupa por **mes del plan/cobro**, independientemente de cuándo se recibió el dinero. Historial e indicadores continúan usando la fecha efectiva de pago. Un mes sin cobro no implica deuda. Los servicios extra tienen su propia planilla (ver abajo).

Aplicar una vez `supabase/migrations/20261112d_planilla_pagos.sql` después de la actualización anterior. Agrega acuerdos por alumno, mes de cobro y confirmación por lote. El lote se guarda completo o se revierte; un reintento devuelve los mismos registros. Pruebas aisladas: `tests/sql/payment_sheet.sql` y `tests/test_payment_sheet.py`.

## Planilla de servicios extra

Sobre la planilla, el selector **Planilla de** cambia entre **OpenBox** y cada servicio extra activo (Box, Yoga, Recovery…). Cada servicio usa el modo de cobro configurado en **Servicios extra**:

- **Mensual:** misma grilla que OpenBox. Aparecen las personas inscritas en el servicio durante el año (por WhatsApp o manualmente) y quienes ya tienen cobros. Cada casilla indica cuántas clases tuvo la persona ese mes. Marca meses y confirma varios pagos juntos; el valor parte del precio para alumnos o externos.
- **Por clase:** misma tabla, con las personas en filas y una columna por cada clase del mes elegido (por ejemplo «Jue 03», «Jue 10»). Marca las clases pagadas y registra varios pagos juntos. «—» indica que la persona no estaba inscrita en esa clase. Cada inscripción admite un solo cobro vigente.

Los pagos de servicios aparecen también en Por cobrar, Historial, Resumen anual y los reportes como «servicio extra». Las personas externas se cobran por su nombre. Para anular un cobro, búscalo en Historial.

Requiere `supabase/migrations/20261203_servicios_extra_unificados.sql`. Pruebas: `tests/test_service_billing.py`, `tests/test_service_views.py` y `tests/sql/service_payments.sql` (solo en base aislada).
