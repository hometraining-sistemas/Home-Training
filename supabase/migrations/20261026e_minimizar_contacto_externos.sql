-- Minimización de datos: no se guarda contacto de personas externas (solo nombre).
alter table public.service_participants drop column external_contact;
