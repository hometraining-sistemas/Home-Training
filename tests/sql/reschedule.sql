begin;
insert into auth.users(id,email,raw_user_meta_data) values
 ('10000000-0000-0000-0000-000000000001','admin@test.invalid','{}'),
 ('10000000-0000-0000-0000-000000000002','teacher@test.invalid','{}');
update public.profiles set active = true;
update public.profiles set role = 'admin' where id = '10000000-0000-0000-0000-000000000001';
set local role authenticated;
set local request.jwt.claim.sub = '10000000-0000-0000-0000-000000000001';
insert into public.students(id,full_name,nickname) values
 ('20000000-0000-0000-0000-000000000001','Alumno uno','Uno'),
 ('20000000-0000-0000-0000-000000000002','Alumno dos','Dos');
insert into public.student_plans(id,student_id,plan_name,open_box_total,starts_on,expires_on)
 values ('30000000-0000-0000-0000-000000000001','20000000-0000-0000-0000-000000000001','Prueba',12,current_date-7,current_date+30);
insert into public.blocks(id,name,weekdays,start_time,end_time,capacity) values
 ('40000000-0000-0000-0000-000000000001','Prueba','{1,2,3,4,5,6,7}','18:00','19:00',3);
insert into public.block_sessions(id,block_id,session_date,capacity) values
 ('50000000-0000-0000-0000-000000000001','40000000-0000-0000-0000-000000000001',current_date-1,3),
 ('50000000-0000-0000-0000-000000000002','40000000-0000-0000-0000-000000000001',current_date+2,1);
insert into public.enrollments(id,block_session_id,student_id,source) values
 ('60000000-0000-0000-0000-000000000001','50000000-0000-0000-0000-000000000001','20000000-0000-0000-0000-000000000001','manual'),
 ('60000000-0000-0000-0000-000000000002','50000000-0000-0000-0000-000000000002','20000000-0000-0000-0000-000000000002','manual');

do $$
declare result jsonb; used int; old_id uuid := '60000000-0000-0000-0000-000000000001'; new_id uuid; cancelled_id uuid;
  block_id uuid := '40000000-0000-0000-0000-000000000001';
begin
  select open_box_used into used from public.student_plans where id = '30000000-0000-0000-0000-000000000001';
  assert used = 1, 'saldo inicial';
  begin
    perform public.reschedule_enrollment(old_id,block_id,current_date+2);
    raise exception 'Se permitió reagendar a una clase llena';
  exception when raise_exception then
    if sqlerrm not like '%cupos%' then raise; end if;
  end;
  assert (select status = 'enrolled' from public.enrollments where id = old_id), 'fallo conserva la reserva';
  select open_box_used into used from public.student_plans where id = '30000000-0000-0000-0000-000000000001';
  assert used = 1, 'fallo conserva el saldo';
  result := public.reschedule_enrollment(old_id,block_id,current_date+1);
  new_id := (result->>'enrollment_id')::uuid;
  assert (select status = 'cancelled' and refunded from public.enrollments where id = old_id), 'devuelve incluso fuera de plazo';
  assert (select status = 'enrolled' from public.enrollments where id = new_id), 'crea nueva inscripción';
  assert exists(select 1 from public.block_sessions s where s.id = (result->>'session_id')::uuid and s.session_date = current_date+1), 'crea la sesión faltante';
  select open_box_used into used from public.student_plans where id = '30000000-0000-0000-0000-000000000001';
  assert used = 1, 'reagendar no descuenta dos veces';
  update public.blocks set active = false where id = block_id;
  begin
    perform public.reschedule_enrollment(new_id,block_id,current_date+3);
    raise exception 'Se permitió un horario inactivo';
  exception when raise_exception then
    if sqlerrm not like '%activo%' then raise; end if;
  end;
  begin
    insert into public.enrollments(block_session_id,student_id,source)
      values ((result->>'session_id')::uuid,'20000000-0000-0000-0000-000000000002','manual');
    raise exception 'Se permitió reservar directamente en un horario inactivo';
  exception when raise_exception then
    if sqlerrm not like '%inactivo%' then raise; end if;
  end;
  assert (select status = 'enrolled' from public.enrollments where id = new_id), 'desactivar conserva las reservas';
  update public.blocks set active = true where id = block_id;
  insert into public.block_sessions(id,block_id,session_date,capacity) values
    ('50000000-0000-0000-0000-000000000004',block_id,current_date+4,3);
  insert into public.enrollments(block_session_id,student_id,source)
    values ('50000000-0000-0000-0000-000000000004','20000000-0000-0000-0000-000000000001','manual') returning id into cancelled_id;
  update public.enrollments set status = 'cancelled' where id = cancelled_id;
  result := public.reschedule_enrollment(new_id,block_id,current_date+4);
  assert (result->>'enrollment_id')::uuid = cancelled_id, 'reutiliza inscripción de destino cancelada';
  select open_box_used into used from public.student_plans where id = '30000000-0000-0000-0000-000000000001';
  assert used = 1, 'saldo correcto al reactivar destino cancelado';
  raise notice 'OK: sesiones sin generar, rollback, cupos, inactivos, saldo y reactivación';
end $$;
set local request.jwt.claim.sub = '10000000-0000-0000-0000-000000000002';
do $$
begin
  begin
    perform public.reschedule_enrollment('60000000-0000-0000-0000-000000000001','40000000-0000-0000-0000-000000000001',current_date+5);
    raise exception 'Un profesor pudo reagendar';
  exception when raise_exception then
    if sqlerrm not like '%administrador%' then raise; end if;
  end;
end $$;
rollback;
