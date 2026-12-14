-- Dashboard: en las vistas reporting la columna alumno_anonimo pasa a mostrar el nombre del alumno
-- (se mantiene el nombre de la columna para no romper los gráficos de Data Studio). Se agrega "alumno" a asistencia.

create or replace view reporting.alumnos_riesgo as
select s.full_name as alumno_anonimo,
       sp.plan_name as plan,
       sp.expires_on as vencimiento,
       (current_date - la.ultima_asistencia::date) as dias_sin_asistir,
       case
         when la.ultima_asistencia is null then 'Nunca asistió'
         when (current_date - la.ultima_asistencia::date) <= 21 then '15–21 días'
         when (current_date - la.ultima_asistencia::date) <= 30 then '22–30 días'
         else 'Más de 30 días'
       end as tramo_inactividad,
       s.full_name as alumno
from students s
join lateral (select p.plan_name, p.expires_on, p.starts_on
              from student_plans p
              where p.student_id = s.id and p.status = 'active' and p.expires_on >= current_date
              order by p.expires_on limit 1) sp on true
left join lateral (select max(a.recorded_at) as ultima_asistencia
                   from attendance a where a.student_id = s.id) la on true
where s.active
  and (la.ultima_asistencia < now() - interval '14 days'
       or (la.ultima_asistencia is null and sp.starts_on <= current_date - 7));

create or replace view reporting.limite_semanal as
select s.full_name as alumno_anonimo,
       date_trunc('week', bs.session_date::timestamp)::date as semana,
       sp.plan_name as plan,
       count(*)::integer as reservas,
       p.weekly_limit as limite,
       (count(*) - p.weekly_limit)::integer as exceso,
       s.full_name as alumno
from enrollments e
join block_sessions bs on bs.id = e.block_session_id
join student_plans sp on sp.id = e.student_plan_id
join plans p on p.id = sp.plan_id
join students s on s.id = e.student_id
where e.status = 'enrolled' and p.weekly_limit is not null
group by e.student_id, s.full_name, date_trunc('week', bs.session_date::timestamp)::date, sp.plan_name, p.weekly_limit
having count(*) > p.weekly_limit;

create or replace view reporting.planes as
select s.full_name as alumno_anonimo,
       sp.plan_name as plan,
       sp.starts_on as inicio,
       sp.expires_on as vencimiento,
       sp.open_box_total as clases_total,
       sp.open_box_used as clases_usadas,
       sp.status as estado,
       (sp.expires_on >= current_date and sp.status = 'active') as vigente,
       (sp.expires_on - current_date) as dias_para_vencer,
       case when sp.open_box_total is null then null
            else greatest(sp.open_box_total - coalesce(sp.open_box_used, 0), 0) end as clases_restantes,
       case when sp.open_box_total is null then 'Ilimitado' else 'Con cupo' end as tipo_cupo,
       s.full_name as alumno
from student_plans sp
join students s on s.id = sp.student_id;

create or replace view reporting.asistencia as
select a.recorded_at::date as fecha_registro,
       bs.session_date as fecha_clase,
       b.name as bloque,
       s.full_name as alumno_anonimo,
       p.full_name as profesor,
       to_char(bs.session_date, 'YYYY-MM') as mes,
       s.full_name as alumno
from attendance a
join block_sessions bs on bs.id = a.block_session_id
join blocks b on b.id = bs.block_id
join students s on s.id = a.student_id
left join profiles p on p.id = a.recorded_by
where a.status = 'present';
