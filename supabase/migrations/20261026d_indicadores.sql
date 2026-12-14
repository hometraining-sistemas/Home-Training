-- Vistas para el dashboard (respetan los permisos de quien consulta) y registro de exportaciones.
create view public.v_sesiones_resumen with (security_invoker = true) as
select bs.id as session_id, bs.session_date, b.name as bloque, b.start_time, bs.capacity, bs.teacher_id,
       (select count(*) from public.enrollments e where e.block_session_id = bs.id and e.status = 'enrolled') as inscritos,
       (select count(*) from public.attendance a where a.block_session_id = bs.id and a.status = 'present') as presentes
from public.block_sessions bs
join public.blocks b on b.id = bs.block_id
where bs.status = 'scheduled';

create view public.v_ingresos_mensuales with (security_invoker = true) as
select date_trunc('month', paid_at at time zone 'America/Santiago')::date as mes,
       sum(amount) as total, count(*) as pagos
from public.payments where status = 'paid' and paid_at is not null
group by 1;

create view public.v_alumnos_riesgo with (security_invoker = true) as
select s.id as student_id, s.nickname, s.full_name, sp.plan_name, sp.expires_on,
       la.ultima_asistencia::date as ultima_asistencia,
       (current_date - la.ultima_asistencia::date) as dias_sin_asistir
from public.students s
join lateral (select plan_name, expires_on, starts_on from public.student_plans
              where student_id = s.id and status = 'active' and expires_on >= current_date
              order by expires_on limit 1) sp on true
left join lateral (select max(recorded_at) as ultima_asistencia from public.attendance where student_id = s.id) la on true
where s.active
  and (la.ultima_asistencia < now() - interval '14 days'
       or (la.ultima_asistencia is null and sp.starts_on <= current_date - 7));

create view public.v_limite_semanal with (security_invoker = true) as
select e.student_id, s.nickname, date_trunc('week', bs.session_date)::date as semana,
       count(*) as reservas, p.weekly_limit
from public.enrollments e
join public.block_sessions bs on bs.id = e.block_session_id
join public.students s on s.id = e.student_id
join public.student_plans sp on sp.id = e.student_plan_id
join public.plans p on p.id = sp.plan_id
where e.status = 'enrolled' and p.weekly_limit is not null
group by e.student_id, s.nickname, 3, p.weekly_limit
having count(*) > p.weekly_limit;

revoke all on public.v_sesiones_resumen, public.v_ingresos_mensuales, public.v_alumnos_riesgo, public.v_limite_semanal from anon;

create function public.log_export(p_dataset text) returns void
language sql security definer set search_path = '' as $$
  insert into public.audit_log (user_id, action, table_name)
  select auth.uid(), 'EXPORT', p_dataset where private.is_admin();
$$;
revoke execute on function public.log_export(text) from public, anon;
grant execute on function public.log_export(text) to authenticated;
