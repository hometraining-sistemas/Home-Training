-- Solo base aislada. Todos los datos se revierten.
begin;
insert into auth.users(id,email,raw_user_meta_data) values('11000000-0000-0000-0000-000000000001','sheet@test.invalid','{}');
update public.profiles set active=true,role='admin' where id='11000000-0000-0000-0000-000000000001';
set local role authenticated;
set local request.jwt.claim.sub='11000000-0000-0000-0000-000000000001';
insert into public.students(id,full_name,nickname) values('21000000-0000-0000-0000-000000000001','Ana','sheet-Ana'),('21000000-0000-0000-0000-000000000002','Beto','sheet-Beto');
do $$
declare plan uuid; a uuid:='21000000-0000-0000-0000-000000000001'; b uuid:='21000000-0000-0000-0000-000000000002';
 request uuid:=gen_random_uuid(); payload jsonb; first jsonb; pending jsonb; before_count int;
begin
 select id into plan from public.plans where active order by price limit 1;
 perform public.save_student_billing(a,plan,35000);perform public.save_student_billing(b,plan,40000);
 payload:=jsonb_build_array(jsonb_build_object('student_id',a,'month','2025-01-01','plan_id',plan,'starts_on','2025-01-01','amount',35000,'expected_amount',35000,'method','efectivo','paid_on','2025-01-02','payment_ids','[]'::jsonb),jsonb_build_object('student_id',b,'month','2025-01-01','plan_id',plan,'starts_on','2025-01-01','amount',40000,'expected_amount',40000,'method','transferencia','paid_on','2025-01-02','payment_ids','[]'::jsonb));
 first:=public.register_payment_batch(request,payload);
 assert jsonb_array_length(first)=2;
 assert public.register_payment_batch(request,payload)=first,'reintento devuelve mismos pagos';
 assert (select count(*)=2 from public.payments),'sin duplicados';
 begin
  perform public.register_payment_batch(gen_random_uuid(),payload);
  raise exception 'Aceptó mes pagado';
 exception when raise_exception then if sqlerrm not like '%ya tiene un pago%' then raise; end if;end;
 -- Un error en el segundo alumno debe revertir el primero.
 payload:=jsonb_set(payload,'{0,month}','"2025-06-01"');payload:=jsonb_set(payload,'{0,starts_on}','"2025-06-01"');
 select count(*) into before_count from public.payments;
 begin
  perform public.register_payment_batch(gen_random_uuid(),payload);
  raise exception 'Aceptó lote parcial';
 exception when raise_exception then if sqlerrm not like '%ya tiene un pago%' then raise; end if;end;
 assert (select count(*)=before_count from public.payments),'revierte lote completo';
 pending:=public.assign_plan_and_payment(a,plan,'2025-08-01',30,10000,'pending');
 payload:=jsonb_build_array(jsonb_build_object('student_id',a,'month','2025-08-01','amount',9000,'expected_amount',10000,'method','debito','paid_on','2025-08-02','payment_ids',jsonb_build_array(pending->'payment'->>'id')));
 perform public.register_payment_batch(gen_random_uuid(),payload);
 assert (select status='paid' and amount=9000 and billing_month='2025-08-01' from public.payments where id=(pending->'payment'->>'id')::uuid),'cobra pendiente con ajuste';
 assert (select count(*)=3 from public.student_plans),'no renueva al cobrar pendiente';
 raise notice 'OK: lote atómico, reintentos, mes pagado y pendiente sin duplicar plan';
end $$;
update public.profiles set role='teacher' where id=auth.uid();
do $$ begin
 begin perform public.register_payment_batch(gen_random_uuid(),'[]');raise exception 'Profesor autorizado';
 exception when raise_exception then if sqlerrm not like '%Solo el administrador%' then raise;end if;end;
end $$;
rollback;
