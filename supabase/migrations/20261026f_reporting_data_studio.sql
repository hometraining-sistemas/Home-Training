-- Esquema "reporting": vistas SIN nombres ni datos de contacto para Data Studio (solo lectura).
-- El esquema no está expuesto por la API de Supabase; solo lo lee el rol "datastudio".
create schema if not exists reporting;
revoke all on schema reporting from public, anon, authenticated;

create view reporting.sesiones as
select bs.session_date as fecha, extract(isodow from bs.session_date)::int as dia_semana,
       b.name as bloque, b.start_time as hora_inicio, bs.capacity as cupos,
       (select count(*) from public.enrollments e where e.block_session_id = bs.id and e.status = 'enrolled') as inscritos,
       (select count(*) from public.attendance a where a.block_session_id = bs.id and a.status = 'present') as presentes
from public.block_sessions bs join public.blocks b on b.id = bs.block_id
where bs.status = 'scheduled';

create view reporting.asistencia as
select a.recorded_at::date as fecha_registro, bs.session_date as fecha_clase, b.name as bloque,
       md5(a.student_id::text) as alumno_anonimo, p.full_name as profesor
from public.attendance a
join public.block_sessions bs on bs.id = a.block_session_id
join public.blocks b on b.id = bs.block_id
left join public.profiles p on p.id = a.recorded_by
where a.status = 'present';

create view reporting.pagos as
select (coalesce(pg.paid_at, pg.created_at) at time zone 'America/Santiago')::date as fecha,
       pg.amount as monto, pg.status as estado, pg.method as metodo, sp.plan_name as plan,
       case when pg.service_participant_id is not null then 'servicio extra' else 'plan' end as origen
from public.payments pg left join public.student_plans sp on sp.id = pg.student_plan_id;

create view reporting.planes as
select md5(sp.student_id::text) as alumno_anonimo, sp.plan_name as plan, sp.starts_on as inicio, sp.expires_on as vencimiento,
       sp.open_box_total as clases_total, sp.open_box_used as clases_usadas, sp.status as estado,
       (sp.expires_on >= current_date and sp.status = 'active') as vigente
from public.student_plans sp;

create view reporting.alumnos_riesgo as
select md5(student_id::text) as alumno_anonimo, plan_name as plan, expires_on as vencimiento, dias_sin_asistir
from public.v_alumnos_riesgo;

do $$
begin
  if not exists (select 1 from pg_roles where rolname = 'datastudio') then
    create role datastudio login noinherit;   -- sin contraseña: la define el administrador del proyecto
  end if;
end $$;
grant usage on schema reporting to datastudio;
grant select on all tables in schema reporting to datastudio;
alter default privileges in schema reporting grant select on tables to datastudio;
