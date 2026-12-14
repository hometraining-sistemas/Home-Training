-- Dashboard página 4 (Retención de alumnos): columnas calculadas en las vistas de reporting.
-- Idempotente: create or replace view agregando columnas al final (no rompe las existentes).

create or replace view reporting.planes as
select md5(student_id::text) as alumno_anonimo,
       plan_name as plan,
       starts_on as inicio,
       expires_on as vencimiento,
       open_box_total as clases_total,
       open_box_used as clases_usadas,
       status as estado,
       (expires_on >= current_date and status = 'active') as vigente,
       (expires_on - current_date) as dias_para_vencer,
       case when open_box_total is null then null
            else greatest(open_box_total - coalesce(open_box_used, 0), 0) end as clases_restantes,
       case when open_box_total is null then 'Ilimitado' else 'Con cupo' end as tipo_cupo
from student_plans sp;

create or replace view reporting.alumnos_riesgo as
select md5(s.id::text) as alumno_anonimo,
       sp.plan_name as plan,
       sp.expires_on as vencimiento,
       (current_date - la.ultima_asistencia::date) as dias_sin_asistir,
       case
         when la.ultima_asistencia is null then 'Nunca asistió'
         when (current_date - la.ultima_asistencia::date) <= 21 then '15–21 días'
         when (current_date - la.ultima_asistencia::date) <= 30 then '22–30 días'
         else 'Más de 30 días'
       end as tramo_inactividad
from students s
join lateral (select p.plan_name, p.expires_on, p.starts_on
              from student_plans p
              where p.student_id = s.id and p.status = 'active' and p.expires_on >= current_date
              order by p.expires_on limit 1) sp on true
left join lateral (select max(a.recorded_at) as ultima_asistencia
                   from attendance a where a.student_id = s.id) la on true
where s.active
  and (la.ultima_asistencia < (now() - interval '14 days')
       or (la.ultima_asistencia is null and sp.starts_on <= (current_date - 7)));
