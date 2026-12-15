# Profesores y asistencia

## Activación

1. Ejecutar completo `supabase/migrations/20261112e_profesores_asistencia.sql` en SQL Editor con rol `postgres`. Requiere el esquema de actividades ya instalado. No crea usuarios, alumnos ni cobros de prueba.
2. Para crear cuentas y cambiar contraseñas desde el administrador, añadir a los secretos del **servidor**:

   ```toml
   SUPABASE_SERVICE_ROLE_KEY = "clave_privada_de_servidor_del_mismo_proyecto"
   ```

   En localhost se agrega a `.streamlit/secrets.toml`, que está excluido de Git. En Streamlit se configura en los secretos del despliegue. Mantener `SUPABASE_KEY` como clave pública: las sesiones normales siguen usando sus permisos y RLS. No compartir la clave privada en capturas, mensajes, archivos versionados ni código del navegador.
3. Reiniciar Streamlit después de modificar secretos.

La clave privada solo se utiliza en el servidor para las operaciones de Auth. Antes de cada acceso se valida el usuario con Supabase Auth y se consulta su perfil actual: debe seguir activo y ser administrador. La asistencia no necesita esta clave privada.

## Administrador

En **Más opciones → Profesores**:

- Crear un profesor con nombre, correo y contraseña inicial. La cuenta queda confirmada, activa y con rol profesor.
- Editar nombre, rol y acceso activo de cuentas existentes. No se permite quitarse el propio acceso de administrador desde la pantalla.
- Editar el correo de acceso de un profesor desde «Editar acceso». Se actualiza en Auth conservando su identificador y el historial; después puede asignarse una contraseña con «Contraseña». Si no se puede consultar Auth, el correo queda bloqueado y se explica el error para evitar sobrescribirlo a ciegas.
- Cambiar la contraseña de cualquier cuenta, de profesor o de administrador, incluida la propia. La anterior no se muestra. Entregar las credenciales a la persona por un medio privado. Al cambiar la propia, la sesión se renueva con la nueva contraseña.
- Buscar por nombre/correo y filtrar activos/inactivos.
- Pulsar el nombre para abrir la ficha: correo, teléfono si existe en Auth, rol, estado, creación, último inicio de sesión y confirmación del correo. Solo se consultan campos de presentación, sin contraseñas ni tokens.

Si Auth crea una cuenta pero falla su activación, se intenta revertir únicamente esa cuenta nueva. Si no se puede confirmar el resultado, se muestra un aviso para revisar la lista antes de repetir la operación. No se modifica una cuenta existente cuando se intenta crear un correo duplicado.

En **Asistencia**, el administrador tiene la agenda del día y el registro mensual anterior. Puede corregir registros desde el detalle de cada clase.

## Profesor

Al iniciar sesión ve **Clases y asistencia**, con clases de todos los profesores y cuatro modalidades: OpenBox, personalizados, actividades grupales y servicios. Puede elegir cualquier fecha y abrir una lista sin recargar toda la aplicación. No tiene acceso a cobros ni contactos desde este panel.

Marca **Asistió / No asistió**, revisa el número de cambios y pulsa **Guardar asistencia**. También puede marcar todos los pendientes como presentes. El guardado es atómico y queda a su nombre; las correcciones posteriores corresponden al administrador. Repetir una confirmación idéntica no duplica asistencia ni vuelve a consumir una clase personalizada.

**Añadir persona sin reserva** permite elegir alumnos activos en varias filas de búsqueda (con «Añadir otro alumno» y «Quitar») o crear una ficha mínima con nombre y apodo. Las filas vacías se omiten y los duplicados se rechazan. La incorporación múltiple registra cada persona por separado; si alguna falla, informa cuántas se completaron y permite reintentar sin repetir las anteriores. La persona queda inscrita y presente en la misma transacción. No exige plan vigente ni crea cobros. La ficha nueva queda incompleta para revisión administrativa. Se respetan los dos cupos máximos de las clases personalizadas; si falla la incorporación, se revierte también la ficha creada. Las reservas y asistencias conservan las reglas actuales de consumo de sesiones.

En servicios, los participantes pertenecen al servicio y la asistencia se registra por sesión. Agregar un participante lo incorpora a ese servicio, sin generar pago.

## Validación sin datos reales

- `tests/test_staff_accounts.py`: Auth simulado, verificación de rol actual, creación, compensación ante fallo y contraseñas.
- `tests/test_staff_attendance.py`: agenda y listas con datos ficticios, incluyendo clases de otro profesor.
- `tests/sql/staff_attendance.sql`: ejecutar únicamente en PostgreSQL aislado. Verifica las cuatro modalidades, cuentas inactivas, referencias de otra clase, cupos y reintentos; revierte sus datos al terminar.

Las comprobaciones de navegador usan vistas independientes con clientes ficticios. No se conectan a Supabase ni crean cuentas reales.

## Listas y registro del equipo

La agenda muestra «Lista completa» en verde solo cuando todas las personas inscritas tienen un estado guardado, incluyendo ausencias. Una lista parcialmente registrada queda como «Lista parcial». Los bloques vacíos permanecen visibles como «Sin inscritos» y permiten añadir personas sin reserva. Se muestra el nombre y rol de quienes registraron alumnos.

En Profesores, «Asistencia de profesores: confirmar clases y jornadas» contiene el registro confirmado por el administrador. Dentro de ese panel, «Consultar quién pasó las listas de alumnos» muestra evidencia adicional: clases y fechas con registros propios, además de las clases asignadas sin registros hasta hoy. Esa evidencia distingue al profesor asignado de quien pasó la lista, pero no confirma una jornada automáticamente. Una lista vacía o sin registrar no acredita una falta.

Si Supabase rechaza la consulta de cuentas, comprobar que `SUPABASE_SERVICE_ROLE_KEY` sea una clave privada de servidor del mismo proyecto. No reemplazar `SUPABASE_KEY`, que sigue siendo pública. El cliente administrativo no conserva sesiones ni refresca tokens de profesores.

## Asistencia confirmada de profesores

Aplicar `supabase/migrations/20261113_asistencia_profesores.sql`. El administrador elige profesor, fecha y tipo: clase específica, mañana, tarde o día completo. Puede confirmar presencia o registrar una ausencia con motivo. No se confirman fechas futuras ni se crean ausencias por falta de registros. La mañana y la tarde se seleccionan expresamente; no se deducen de pasar una lista ni se requiere fijar un horario de corte.

Cada confirmación identifica al administrador y la fecha de registro. El guardado repetido no crea duplicados. Se puede corregir o anular con motivo; los cambios quedan auditados. Para cambiar entre día completo y medios días debe anularse primero el registro previo. Una clase y una mañana de la misma fecha cuentan como un solo día con asistencia, aunque se muestran por separado. Se puede filtrar el mes y profesor y descargar CSV. No se guardan tarifas, no se calculan sueldos ni se realizan pagos; ese trabajo lo hace el administrador fuera de este registro.

La regla de alumnos sin cobertura sigue pendiente: no se generan deudas automáticas. La primera falta perdonada necesita definir su período y si aplica a personalizadas antes de modificar consumos.
