-- Regresión para una base PostgreSQL de prueba con las migraciones aplicadas.
-- Todo el contenido de esta prueba se revierte al terminar.
begin;
insert into auth.users(id, email, raw_user_meta_data) values
 ('10000000-0000-0000-0000-000000000001', 'admin@test.invalid', '{}'),
 ('10000000-0000-0000-0000-000000000002', 'teacher@test.invalid', '{}'),
 ('10000000-0000-0000-0000-000000000003', 'other@test.invalid', '{}');
update public.profiles set active = true;
update public.profiles set role = 'admin' where id = '10000000-0000-0000-0000-000000000001';
set local role authenticated;
set local request.jwt.claim.sub = '10000000-0000-0000-0000-000000000001';
insert into public.students(id, full_name, nickname) values ('20000000-0000-0000-0000-000000000001', 'Alumno de prueba', 'Test');
insert into public.student_plans(id,student_id,plan_name,open_box_total,starts_on,expires_on)
 values ('30000000-0000-0000-0000-000000000001','20000000-0000-0000-0000-000000000001','Prueba',12,current_date,current_date+30);
insert into public.block_sessions(id,block_id,session_date,capacity)
 select '40000000-0000-0000-0000-000000000001',id,current_date+20,3 from public.blocks limit 1;
insert into public.activities(id,name) values ('50000000-0000-0000-0000-000000000001','Spinning de prueba');
insert into public.activity_sessions(id,activity_id,starts_at,capacity,teacher_id) values
 ('60000000-0000-0000-0000-000000000001','50000000-0000-0000-0000-000000000001',now(),2,'10000000-0000-0000-0000-000000000002'),
 ('60000000-0000-0000-0000-000000000002','50000000-0000-0000-0000-000000000001',now()+interval '1 day',1,'10000000-0000-0000-0000-000000000002');

do $$
declare result jsonb; used int; n int; before_lists int;
begin
  -- Una lista mixta conserva el descuento de OpenBox y registra externos por clase.
  result := public.import_registration_lists('mixta', '[
    {"kind":"open_box","session_id":"40000000-0000-0000-0000-000000000001","student_id":"20000000-0000-0000-0000-000000000001","name":"Test"},
    {"kind":"activity","session_id":"60000000-0000-0000-0000-000000000001","student_id":null,"name":"Externa"}
  ]');
  assert result->>'inserted' = '2', 'importación mixta';
  select open_box_used into used from public.student_plans where id = '30000000-0000-0000-0000-000000000001';
  assert used = 1, 'descuento OpenBox al reservar';
  result := public.import_registration_lists('mixta repetida', '[
    {"kind":"open_box","session_id":"40000000-0000-0000-0000-000000000001","student_id":"20000000-0000-0000-0000-000000000001","name":"Test"},
    {"kind":"activity","session_id":"60000000-0000-0000-0000-000000000001","student_id":null,"name":"EXTERNA"}
  ]');
  assert result->>'inserted' = '0' and result->>'skipped' = '2', 'deduplicación';
  select open_box_used into used from public.student_plans where id = '30000000-0000-0000-0000-000000000001';
  assert used = 1, 'repetir una lista no descuenta dos veces';
  -- La misma persona puede inscribirse en otra clase sin compartir asistencia.
  result := public.import_registration_lists('otra fecha', '[
    {"kind":"activity","session_id":"60000000-0000-0000-0000-000000000002","student_id":null,"name":"Externa"}
  ]');
  assert result->>'inserted' = '1', 'inscripción por fecha';
  select count(*) into n from public.activity_attendance;
  assert n = 0, 'inscripción no marca asistencia';
  -- Una clase llena revierte también las filas anteriores de la misma llamada.
  select count(*) into before_lists from public.whatsapp_lists;
  begin
    perform public.import_registration_lists('debe revertirse', '[
      {"kind":"activity","session_id":"60000000-0000-0000-0000-000000000001","student_id":null,"name":"Primera"},
      {"kind":"activity","session_id":"60000000-0000-0000-0000-000000000002","student_id":null,"name":"Sin cupo"}
    ]');
    raise exception 'Se aceptó una clase llena';
  exception when raise_exception then
    if sqlerrm not like '%cupos%' then raise; end if;
  end;
  assert not exists(select 1 from public.activity_enrollments where external_name = 'Primera'), 'rollback de inscripciones';
  select count(*) into n from public.whatsapp_lists;
  assert n = before_lists, 'rollback del respaldo de lista';
  -- Las canceladas no se reactivan al importar de nuevo.
  update public.activity_enrollments set status = 'cancelled' where session_id = '60000000-0000-0000-0000-000000000002';
  result := public.import_registration_lists('cancelada repetida', '[
    {"kind":"activity","session_id":"60000000-0000-0000-0000-000000000002","student_id":null,"name":"Externa"}
  ]');
  assert result->>'inserted' = '0', 'cancelación conservada';
  assert not exists(select 1 from public.payments), 'no crea pagos';
end $$;

set local request.jwt.claim.sub = '10000000-0000-0000-0000-000000000003';
do $$
begin
  begin
    perform public.import_registration_lists('prohibida', '[]');
    raise exception 'Un profesor importó listas';
  exception when raise_exception then
    if sqlerrm not like '%administrador%' then raise; end if;
  end;
  -- Si falta el profesor asignado, cualquier otro profesor puede pasar la lista.
  insert into public.activity_attendance(enrollment_id,status)
    select id,'present' from public.activity_enrollments where session_id = '60000000-0000-0000-0000-000000000001';
  assert exists(select 1 from public.activity_attendance
    where recorded_by = '10000000-0000-0000-0000-000000000003'), 'otro profesor puede marcar la clase';
end $$;
set local request.jwt.claim.sub = '10000000-0000-0000-0000-000000000002';
do $$
declare changed int;
begin
  update public.activity_attendance set status = 'absent';
  get diagnostics changed = row_count;
  assert changed = 0, 'las correcciones quedan para el administrador';
end $$;
set local request.jwt.claim.sub = '10000000-0000-0000-0000-000000000001';
update public.activity_attendance set status = 'absent';
do $$
begin
  assert (select count(*) = 1 from public.activity_attendance where status = 'absent'), 'admin puede corregir';
  raise notice 'OK: importación, deduplicación, planes, fechas, rollback, cupos y permisos';
end $$;
rollback;
