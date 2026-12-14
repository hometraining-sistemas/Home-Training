# Traspaso al dueño del gimnasio (checklist)

La guía exige que la solución no dependa de cuentas personales del equipo. Antes del Hito Final:

- [ ] **GitHub:** transferir el repositorio a una cuenta u organización del gimnasio (Settings → Transfer) o agregarlo como propietario.
- [ ] **Streamlit Community Cloud:** que el dueño cree su cuenta, despliegue la app desde el repositorio y cargue los *secrets*.
- [ ] **Supabase:** transferir el proyecto a una organización del dueño (Project settings → General → Transfer project) o crear uno nuevo y aplicar `supabase/migrations/`.
- [ ] **Usuarios:** crear la cuenta de administrador del dueño y **eliminar** las cuentas de prueba del equipo; cambiar todas las contraseñas.
- [ ] **Data Studio:** transferir la propiedad del informe y de la fuente de datos; definir la contraseña del rol `datastudio`.
- [ ] **Datos:** reemplazar los datos de prueba por los reales; revisar que no queden alumnos ficticios.
- [ ] **Costos:** informar al dueño que usa planes gratuitos y qué pasaría si decide pasar a planes pagados (las aplicaciones gratuitas de Streamlit pueden dormir por inactividad; los proyectos gratuitos de Supabase pueden pausarse).
- [ ] **Documentación:** entregar manual de usuario, este checklist y el acta de entrega y conformidad.
