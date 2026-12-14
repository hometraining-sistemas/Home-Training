-- Dashboard página 6 (Profesores): columna mes en reporting.asistencia.
-- Idempotente: create or replace view; columnas existentes sin cambios, la nueva va al final.

create or replace view reporting.asistencia as
select a.recorded_at::date as fecha_registro,
       bs.session_date as fecha_clase,
       b.name as bloque,
       md5(a.student_id::text) as alumno_anonimo,
       p.full_name as profesor,
       to_char(bs.session_date, 'YYYY-MM') as mes
from attendance a
join block_sessions bs on bs.id = a.block_session_id
join blocks b on b.id = bs.block_id
left join profiles p on p.id = a.recorded_by
where a.status = 'present';
