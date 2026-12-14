-- Solo base aislada. Todos los datos se revierten. Nunca ejecutar contra producción.
begin;
insert into auth.users(id,email,raw_user_meta_data) values('31000000-0000-0000-0000-000000000001','services@test.invalid','{}');
update public.profiles set active=true,role='admin' where id='31000000-0000-0000-0000-000000000001';
set local role authenticated;
set local request.jwt.claim.sub='31000000-0000-0000-0000-000000000001';
insert into public.students(id,full_name,nickname) values('41000000-0000-0000-0000-000000000001','Ana Servicio','svc-Ana');
do $$
declare box uuid; yoga uuid; box_svc uuid; yoga_svc uuid; ses uuid; ana uuid:='41000000-0000-0000-0000-000000000001';
 e_ana uuid; e_ext uuid; request uuid:=gen_random_uuid(); payload jsonb; first jsonb; n int; part uuid; pending uuid;
begin
 -- Crear servicios: actividad + precio en una sola operación.
 box:=public.save_extra_service(null,'Box test',20000,30000,'monthly');
 yoga:=public.save_extra_service(null,'Yoga test',5000,null,'per_class');
 select id into box_svc from public.extra_services where activity_id=box;
 select id into yoga_svc from public.extra_services where activity_id=yoga;
 assert box_svc is not null and yoga_svc is not null,'servicios ligados a su actividad';
 begin
  perform public.save_extra_service(null,'box TEST',1,1,'monthly');
  raise exception 'Aceptó nombre repetido';
 exception when raise_exception then if sqlerrm not like '%Ya existe%' then raise; end if; end;
 begin
  perform public.save_extra_service(null,'OpenBox',1,1,'monthly');
  raise exception 'Aceptó OpenBox';
 exception when raise_exception then if sqlerrm not like '%OpenBox%' then raise; end if; end;
 -- Editar conserva el vínculo y sincroniza el nombre.
 assert public.save_extra_service(box,'Box test',22000,30000,'monthly')=box;
 assert (select price=22000 from public.extra_services where id=box_svc),'precio editado';

 -- Mensual: un cobro por persona y mes; externos sin alumno.
 payload:=jsonb_build_array(
  jsonb_build_object('service_id',box_svc,'month','2025-03-01','student_id',ana,'amount',22000,'expected_amount',22000,'method','efectivo','paid_on','2025-03-02','payment_ids','[]'::jsonb),
  jsonb_build_object('service_id',box_svc,'month','2025-03-01','external_name','Pedro Externo','amount',30000,'expected_amount',30000,'method','transferencia','paid_on','2025-03-02','payment_ids','[]'::jsonb));
 first:=public.register_service_payment_batch(request,payload);
 assert jsonb_array_length(first)=2;
 assert public.register_service_payment_batch(request,payload)=first,'reintento devuelve lo mismo';
 assert (select count(*)=2 from public.payments where service_participant_id in (select id from public.service_participants where service_id=box_svc)),'sin duplicados';
 assert (select count(*)=2 from public.service_participants where service_id=box_svc),'participantes creados al cobrar';
 begin
  perform public.register_service_payment_batch(gen_random_uuid(),jsonb_build_array(payload->0));
  raise exception 'Aceptó mes pagado';
 exception when raise_exception then if sqlerrm not like '%ya tiene un cobro%' then raise; end if; end;
 -- Lote con un error: se revierte completo.
 select count(*) into n from public.payments;
 begin
  perform public.register_service_payment_batch(gen_random_uuid(),jsonb_build_array(
   jsonb_set(payload->0,'{month}','"2025-04-01"'), payload->1));
  raise exception 'Aceptó lote parcial';
 exception when raise_exception then if sqlerrm not like '%ya tiene un cobro%' then raise; end if; end;
 assert (select count(*)=n from public.payments),'revierte lote completo';

 -- Pendiente existente: se cobra el mismo registro.
 select id into part from public.service_participants where service_id=box_svc and student_id=ana;
 insert into public.payments(student_id,service_participant_id,billing_month,amount,status) values(ana,part,'2025-05-01',22000,'pending') returning id into pending;
 perform public.register_service_payment_batch(gen_random_uuid(),jsonb_build_array(
  jsonb_build_object('service_id',box_svc,'month','2025-05-01','student_id',ana,'amount',20000,'expected_amount',22000,'method','debito','paid_on','2025-05-03','payment_ids',jsonb_build_array(pending))));
 assert (select status='paid' and amount=20000 and method='debito' from public.payments where id=pending),'pendiente cobrado con monto ajustado';

 -- Por clase: la persona sale de la inscripción.
 insert into public.activity_sessions(activity_id,starts_at,capacity) values(yoga,'2025-03-03 19:00-03',10) returning id into ses;
 insert into public.activity_enrollments(session_id,student_id) values(ses,ana) returning id into e_ana;
 insert into public.activity_enrollments(session_id,external_name) values(ses,'Lucía Externa') returning id into e_ext;
 perform public.register_service_payment_batch(gen_random_uuid(),jsonb_build_array(
  jsonb_build_object('service_id',yoga_svc,'enrollment_id',e_ana,'amount',5000,'expected_amount',5000,'method','efectivo','paid_on','2025-03-03','payment_ids','[]'::jsonb),
  jsonb_build_object('service_id',yoga_svc,'enrollment_id',e_ext,'amount',5000,'expected_amount',5000,'method','efectivo','paid_on','2025-03-03','payment_ids','[]'::jsonb)));
 assert (select count(*)=2 from public.payments where activity_enrollment_id in (e_ana,e_ext)),'un cobro por inscripción';
 assert (select student_id=ana from public.payments where activity_enrollment_id=e_ana),'alumno tomado de la inscripción';
 begin
  perform public.register_service_payment_batch(gen_random_uuid(),jsonb_build_array(
   jsonb_build_object('service_id',yoga_svc,'enrollment_id',e_ana,'amount',5000,'expected_amount',5000,'method','efectivo','paid_on','2025-03-03','payment_ids','[]'::jsonb)));
  raise exception 'Cobró dos veces la clase';
 exception when raise_exception then if sqlerrm not like '%ya tiene un cobro%' then raise; end if; end;
 begin
  perform public.register_service_payment_batch(gen_random_uuid(),jsonb_build_array(
   jsonb_build_object('service_id',box_svc,'enrollment_id',e_ana,'month','2025-09-01','student_id',ana,'amount',1,'expected_amount',1,'method','efectivo','paid_on','2025-03-03','payment_ids','[]'::jsonb)));
 exception when raise_exception then raise exception 'Mensual no debe usar la inscripción: %',sqlerrm; end;
 begin
  perform public.register_service_payment_batch(gen_random_uuid(),jsonb_build_array(
   jsonb_build_object('service_id',box_svc,'month','2099-01-01','student_id',ana,'amount',1,'expected_amount',1,'method','efectivo','paid_on','2099-01-01','payment_ids','[]'::jsonb)));
  raise exception 'Aceptó fecha futura';
 exception when raise_exception then if sqlerrm not like '%fecha de pago%' then raise; end if; end;
end $$;

-- Un profesor no puede crear servicios ni registrar cobros.
reset role;
insert into auth.users(id,email,raw_user_meta_data) values('31000000-0000-0000-0000-000000000002','teacher-svc@test.invalid','{}');
update public.profiles set active=true,role='teacher' where id='31000000-0000-0000-0000-000000000002';
set local role authenticated;
set local request.jwt.claim.sub='31000000-0000-0000-0000-000000000002';
do $$ begin
 begin perform public.save_extra_service(null,'Pilates test',1,1,'monthly'); raise exception 'Profesor creó servicio';
 exception when raise_exception then if sqlerrm not like '%Solo el administrador%' then raise; end if; end;
 begin perform public.register_service_payment_batch(gen_random_uuid(),'[{}]'::jsonb); raise exception 'Profesor cobró';
 exception when raise_exception then if sqlerrm not like '%Solo el administrador%' then raise; end if; end;
end $$;
select 'service_payments.sql OK' as result;
rollback;
