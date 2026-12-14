-- DATOS FICTICIOS PARA DEMOSTRACIONES Y PRUEBAS (la guía pide no usar datos reales en demos).
-- Ejecutar en Supabase → SQL Editor. Todos los alumnos tienen apodo "demo_XX": se borran con demo_limpiar.sql.
do $$
declare
  adm uuid; sid uuid; ses record; p_full uuid; p_12 uuid; p_est uuid; sp uuid; i int := 0; kind text; last_day int;
begin
  select id into adm from public.profiles where role = 'admin' and active limit 1;
  if adm is null then raise exception 'Primero crea y activa un administrador'; end if;
  select id into p_full from public.plans where name = 'Full' limit 1;
  select id into p_12 from public.plans where name = '12 Sesiones' limit 1;
  select id into p_est from public.plans where name = 'Estudiante' limit 1;

  -- Sesiones de los últimos 28 días (las futuras las genera la app)
  insert into public.block_sessions (block_id, session_date, capacity)
  select b.id, d::date, b.capacity
  from public.blocks b cross join generate_series(current_date - 28, current_date - 1, interval '1 day') d
  where b.active and extract(isodow from d)::int = any (b.weekdays)
  on conflict (block_id, session_date) do nothing;

  for i in 1..12 loop
    insert into public.students (full_name, nickname, created_by) values (format('Alumno Demo %s', lpad(i::text, 2, '0')), format('demo_%s', lpad(i::text, 2, '0')), adm)
      returning id into sid;
    kind := case when i <= 6 then 'full' when i <= 9 then '12' else 'est' end;
    -- demo_07 vence pronto; demo_12 no asiste hace semanas (alumno en riesgo)
    insert into public.student_plans (student_id, plan_id, plan_name, open_box_total, personal_total, validity_days, starts_on, created_by)
    select sid, pl.id, pl.name, pl.open_box_classes, pl.personal_classes,
           case when i = 7 then 30 else 60 end, current_date - 28, adm
    from public.plans pl where pl.id = case kind when 'full' then p_full when '12' then p_12 else p_est end
    returning id into sp;
    insert into public.payments (student_id, student_plan_id, amount, method, status, paid_at, created_by)
    select sid, sp, pl.price, 'transferencia', case when i in (5, 11) then 'pending' else 'paid' end,
           case when i in (5, 11) then null else now() - interval '27 days' end, adm
    from public.plans pl where pl.id = case kind when 'full' then p_full when '12' then p_12 else p_est end;

    last_day := case when i = 12 then 20 else 1 end;     -- hasta qué día atrás asiste
    for ses in
      select bs.id, bs.session_date from public.block_sessions bs
      where bs.session_date between current_date - 28 and current_date - last_day
        and extract(isodow from bs.session_date) < 6
        and (abs(hashtext(sid::text || bs.id::text)) % 100) < case kind when 'full' then 22 else 7 end
    loop
      insert into public.enrollments (block_session_id, student_id, source, created_by) values (ses.id, sid, 'whatsapp', adm)
        on conflict do nothing;
      if (abs(hashtext(ses.id::text || sid::text)) % 100) < 88 then
        insert into public.attendance (block_session_id, student_id, recorded_by, recorded_at)
        values (ses.id, sid, adm, (ses.session_date + time '19:00') at time zone 'America/Santiago') on conflict do nothing;
      end if;
    end loop;
  end loop;
end $$;
