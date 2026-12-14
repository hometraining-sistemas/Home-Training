-- Pruebas para una base aislada. Todos los registros de prueba se revierten.
begin;
insert into auth.users(id,email,raw_user_meta_data) values
 ('10000000-0000-0000-0000-000000000001','admin@test.invalid','{}'),
 ('10000000-0000-0000-0000-000000000002','teacher@test.invalid','{}');
update public.profiles set active=true;
update public.profiles set role='admin' where id='10000000-0000-0000-0000-000000000001';
set local role authenticated;
set local request.jwt.claim.sub='10000000-0000-0000-0000-000000000001';
insert into public.students(id,full_name,nickname) values ('20000000-0000-0000-0000-000000000001','Alumno de prueba','Alumno');

do $$
declare result jsonb; repeated jsonb; plan_id uuid; assignment uuid; receipt uuid;
  student uuid := '20000000-0000-0000-0000-000000000001';
  day date := (now() at time zone 'America/Santiago')::date;
  plans_before int; payments_before int; n int; personal_before int;
begin
  select id into plan_id from public.plans where active and open_box_classes>0 order by price limit 1;
  result := public.assign_plan_and_payment(student,plan_id,day,30,57000,'paid','transferencia',day,'30000000-0000-0000-0000-000000000001');
  assignment := (result->'student_plan'->>'id')::uuid;
  receipt := (result->'payment'->>'id')::uuid;
  assert result->'payment'->>'status'='paid', 'pago registrado';
  assert (select student_plan_id=assignment and method='transferencia' from public.payments where id=receipt), 'pago asociado al plan correcto';
  repeated := public.assign_plan_and_payment(student,plan_id,day,30,57000,'paid','transferencia',day,'30000000-0000-0000-0000-000000000001');
  assert repeated->>'already_saved'='true', 'reintento reconocido';
  assert (repeated->'payment'->>'id')::uuid=receipt, 'reintento no duplica pago';
  assert (select count(*)=1 from public.student_plans), 'reintento no duplica plan';
  begin
    perform public.assign_plan_and_payment(student,plan_id,day,30,60000,'paid','transferencia',day,'30000000-0000-0000-0000-000000000001');
    raise exception 'Se reutilizó la operación con datos distintos';
  exception when raise_exception then
    if sqlerrm not like '%otros datos%' then raise; end if;
  end;
  select count(*) into plans_before from public.student_plans;
  select count(*) into payments_before from public.payments;
  begin
    -- El pago falla después de crear el plan: ambos deben revertirse.
    perform public.assign_plan_and_payment(student,plan_id,day,30,1000000000000,'paid','efectivo',day,'30000000-0000-0000-0000-000000000002');
    raise exception 'Se aceptó un monto fuera del rango de la tabla';
  exception when numeric_value_out_of_range then null;
  end;
  assert (select count(*)=plans_before from public.student_plans), 'rollback del plan si falla el pago';
  assert (select count(*)=payments_before from public.payments), 'rollback del pago';
  result := public.assign_plan_and_payment(student,plan_id,day,30,15000,'pending','efectivo',day,'30000000-0000-0000-0000-000000000003');
  receipt := (result->'payment'->>'id')::uuid;
  assert (select method is null and paid_at is null from public.payments where id=receipt), 'pendiente sin medio ni fecha de pago';
  begin
    perform public.settle_payment(receipt,'efectivo',day,14000);
    raise exception 'Se aceptó un monto cambiado';
  exception when raise_exception then
    if sqlerrm not like '%monto cambió%' then raise; end if;
  end;
  assert (select status='pending' from public.payments where id=receipt), 'cobro rechazado conserva pendiente';
  result := public.settle_payment(receipt,'debito',day-1,15000);
  assert result->>'already_paid'='false', 'primer cobro';
  assert (select (paid_at at time zone 'America/Santiago')::date=day-1 from public.payments where id=receipt), 'fecha local correcta';
  repeated := public.settle_payment(receipt,'credito',day,15000);
  assert repeated->>'already_paid'='true', 'segundo cobro reconocido';
  assert (select method='debito' and (paid_at at time zone 'America/Santiago')::date=day-1 from public.payments where id=receipt), 'reintento conserva el cobro original';
  assert (select count(*)=2 from public.payments), 'cobrar no crea otro pago';
  begin
    perform public.void_payment(receipt,'Corrección','pending');
    raise exception 'Se anuló con un estado antiguo';
  exception when raise_exception then
    if sqlerrm not like '%estado del pago cambió%' then raise; end if;
  end;
  result := public.void_payment(receipt,'Corrección de registro','paid');
  assert (select status='void' and void_reason='Corrección de registro' and paid_at is not null from public.payments where id=receipt), 'anulado conserva respaldo';
  repeated := public.void_payment(receipt,'Otro motivo','paid');
  assert repeated->>'already_void'='true', 'reintento de anulación';
  assert (select void_reason='Corrección de registro' from public.payments where id=receipt), 'motivo original conservado';
  assert (select count(*)=2 from public.student_plans), 'anular no elimina planes';
  begin
    perform public.settle_payment(receipt,'efectivo',day,15000);
    raise exception 'Se cobró un anulado';
  exception when raise_exception then
    if sqlerrm not like '%anulado%' then raise; end if;
  end;
  select personal_total into personal_before from public.student_plans where id=assignment;
  perform public.add_personal_classes(assignment,3,personal_before);
  begin
    perform public.add_personal_classes(assignment,3,personal_before);
    raise exception 'Se duplicó el ajuste de clases';
  exception when raise_exception then
    if sqlerrm not like '%total de clases cambió%' then raise; end if;
  end;
  assert (select personal_total=personal_before+3 from public.student_plans where id=assignment), 'ajuste sin sobrescritura ni doble incremento';
  raise notice 'OK: plan+pago atómicos, reintentos, fecha Chile, cobro único, anulación y ajuste de clases';
end $$;
set local request.jwt.claim.sub='10000000-0000-0000-0000-000000000002';
do $$
begin
  begin
    perform public.assign_plan_and_payment('20000000-0000-0000-0000-000000000001',(select id from public.plans limit 1),current_date,30,57000,'paid','efectivo');
    raise exception 'Un profesor pudo registrar un plan y pago';
  exception when raise_exception then
    if sqlerrm not like '%administrador%' then raise; end if;
  end;
  begin
    perform public.settle_payment(gen_random_uuid(),'efectivo');
    raise exception 'Un profesor pudo cobrar';
  exception when raise_exception then
    if sqlerrm not like '%administrador%' then raise; end if;
  end;
  begin
    perform public.void_payment(gen_random_uuid(),'Corrección');
    raise exception 'Un profesor pudo anular';
  exception when raise_exception then
    if sqlerrm not like '%administrador%' then raise; end if;
  end;
end $$;
rollback;
