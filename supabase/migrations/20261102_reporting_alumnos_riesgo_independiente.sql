-- La vista reporting.alumnos_riesgo dependía de public.v_alumnos_riesgo (security_invoker),
-- por lo que el rol datastudio recibía "permission denied for table students".
-- Se redefine con la lógica incluida: se ejecuta con los permisos del dueño y no expone nombres ni contactos.
create or replace view reporting.alumnos_riesgo as
select md5(s.id::text) as alumno_anonimo,
       sp.plan_name as plan,
       sp.expires_on as vencimiento,
       (current_date - la.ultima_asistencia::date) as dias_sin_asistir
from public.students s
join lateral (
  select p.plan_name, p.expires_on, p.starts_on
  from public.student_plans p
  where p.student_id = s.id and p.status = 'active' and p.expires_on >= current_date
  order by p.expires_on
  limit 1
) sp on true
left join lateral (
  select max(a.recorded_at) as ultima_asistencia
  from public.attendance a
  where a.student_id = s.id
) la on true
where s.active
  and (la.ultima_asistencia < now() - interval '14 days'
       or (la.ultima_asistencia is null and sp.starts_on <= current_date - 7));
grant select on reporting.alumnos_riesgo to datastudio;
