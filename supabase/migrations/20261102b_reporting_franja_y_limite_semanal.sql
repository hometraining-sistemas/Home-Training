-- Franja horaria (peak / no peak) leída en vivo de time_slots, que edita el administrador.
-- Un bloque es 'Peak' si se cruza con alguna franja peak activa; si no, 'No peak' si se cruza con una no peak; si no, 'Sin clasificar'.
create or replace view reporting.sesiones as
select bs.session_date as fecha,
       (extract(isodow from bs.session_date))::integer as dia_semana,
       b.name as bloque,
       b.start_time as hora_inicio,
       bs.capacity as cupos,
       (select count(*) from public.enrollments e where e.block_session_id = bs.id and e.status = 'enrolled') as inscritos,
       (select count(*) from public.attendance a where a.block_session_id = bs.id and a.status = 'present') as presentes,
       case
         when exists (select 1 from public.time_slots t where t.active and t.kind = 'peak' and b.start_time < t.end_time and b.end_time > t.start_time) then 'Peak'
         when exists (select 1 from public.time_slots t where t.active and t.kind = 'no_peak' and b.start_time < t.end_time and b.end_time > t.start_time) then 'No peak'
         else 'Sin clasificar'
       end as franja
from public.block_sessions bs
join public.blocks b on b.id = bs.block_id
where bs.status = 'scheduled';

-- Alumnos que superaron el límite semanal de su plan (p. ej. «12 Sesiones»). Código anónimo, sin nombres.
create or replace view reporting.limite_semanal as
select md5(e.student_id::text) as alumno_anonimo,
       (date_trunc('week', bs.session_date::timestamp))::date as semana,
       sp.plan_name as plan,
       count(*)::integer as reservas,
       p.weekly_limit as limite,
       (count(*) - p.weekly_limit)::integer as exceso
from public.enrollments e
join public.block_sessions bs on bs.id = e.block_session_id
join public.student_plans sp on sp.id = e.student_plan_id
join public.plans p on p.id = sp.plan_id
where e.status = 'enrolled' and p.weekly_limit is not null
group by e.student_id, (date_trunc('week', bs.session_date::timestamp))::date, sp.plan_name, p.weekly_limit
having count(*) > p.weekly_limit;

grant select on reporting.sesiones, reporting.limite_semanal to datastudio;
