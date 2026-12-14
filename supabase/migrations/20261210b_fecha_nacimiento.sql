-- Fecha de nacimiento para comprobar la edad máxima de los planes (Plan Estudiante: hasta 22 años).
-- Va en student_contacts porque esa tabla solo la puede leer y modificar el administrador,
-- y sus cambios se registran en audit_log sin copiar el dato.
alter table public.student_contacts
  add column if not exists birth_date date check (birth_date >= date '1900-01-01');

comment on column public.student_contacts.birth_date is 'Opcional. Se usa para comprobar la edad máxima del plan.';

-- Avisa a la API de Supabase que hay una columna nueva.
notify pgrst, 'reload schema';
