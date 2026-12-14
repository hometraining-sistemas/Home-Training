-- Solo PostgreSQL aislado. No ejecutar en producción.
begin;
insert into auth.users(id,email,raw_user_meta_data) values
('12000000-0000-0000-0000-000000000001','admin-staff@test.invalid','{}'),
('12000000-0000-0000-0000-000000000002','teacher-staff@test.invalid','{}'),
('12000000-0000-0000-0000-000000000003','other-staff@test.invalid','{}');
update public.profiles set active=true;
update public.profiles set role='admin' where id='12000000-0000-0000-0000-000000000001';
insert into public.students(id,full_name,nickname) values('22000000-0000-0000-0000-000000000001','Alumno prueba','staff-test');
insert into public.personal_sessions(id,teacher_id,starts_at) values('42000000-0000-0000-0000-000000000001','12000000-0000-0000-0000-000000000003',now());
insert into public.activities(id,name) values('52000000-0000-0000-0000-000000000001','Spinning prueba');
insert into public.activity_sessions(id,activity_id,starts_at,capacity,teacher_id) values('62000000-0000-0000-0000-000000000001','52000000-0000-0000-0000-000000000001',now(),12,'12000000-0000-0000-0000-000000000003');
insert into public.extra_services(id,name) values('72000000-0000-0000-0000-000000000001','Recovery prueba');
insert into public.service_sessions(id,service_id,starts_at,teacher_id) values('82000000-0000-0000-0000-000000000001','72000000-0000-0000-0000-000000000001',now(),'12000000-0000-0000-0000-000000000003');
set local role authenticated;
set local request.jwt.claim.sub='12000000-0000-0000-0000-000000000002';
do $$
declare session uuid; ref uuid; repeated uuid; before_students int;
 student uuid:='22000000-0000-0000-0000-000000000001';
 teacher uuid:='12000000-0000-0000-0000-000000000002';
 personal uuid:='42000000-0000-0000-0000-000000000001';
 activity uuid:='62000000-0000-0000-0000-000000000001';
 service uuid:='82000000-0000-0000-0000-000000000001';
begin
 select id into session from public.block_sessions where status='scheduled' limit 1;
 ref:=public.add_class_walkin('open_box',session,student);
 repeated:=public.add_class_walkin('open_box',session,student);
 assert ref=repeated;
 assert (select count(*)=1 from public.enrollments where block_session_id=session and student_id=student),'sin reservas duplicadas';
 assert (select status='present' and recorded_by=teacher from public.attendance where block_session_id=session and student_id=student),'presencia a nombre del profesor';
 ref:=public.add_class_walkin('personal',personal,student);
 assert (select attended and recorded_by=teacher from public.personal_session_students where id=ref),'profesor agrega a clase personalizada de otro';
 assert public.save_class_attendance('personal',personal,jsonb_build_array(jsonb_build_object('id',ref,'status','present')))=0,'reintento no vuelve a descontar';
 begin
  perform public.save_class_attendance('personal',personal,jsonb_build_array(jsonb_build_object('id',ref,'status','absent')));
  raise exception 'Profesor corrigió asistencia previa';
 exception when raise_exception then if sqlerrm not like '%correcciones%' then raise;end if;end;
 ref:=public.add_class_walkin('activity',activity,student);
 assert (select status='present' and recorded_by=teacher from public.activity_attendance where enrollment_id=ref),'Spinning de otro profesor';
 ref:=public.add_class_walkin('service',service,student);
 assert (select status='present' and recorded_by=teacher from public.service_attendance where participant_id=ref and service_session_id=service),'servicio de otro profesor';
 ref:=public.add_class_walkin('personal',personal,null,'22000000-0000-0000-0000-000000000002','Persona nueva','staff-nueva');
 repeated:=public.add_class_walkin('personal',personal,null,'22000000-0000-0000-0000-000000000002','Persona nueva','staff-nueva');
 assert ref=repeated,'reintento de ficha nueva';
 assert (select incomplete and created_via='teacher' from public.students where id='22000000-0000-0000-0000-000000000002'),'ficha mínima';
 select count(*) into before_students from public.students;
 begin
  perform public.add_class_walkin('personal',personal,null,'22000000-0000-0000-0000-000000000003','Tercera persona','staff-tercera');
  raise exception 'Excedió cupo de personalizada';
 exception when raise_exception then if sqlerrm not like '%máximo 2%' then raise;end if;end;
 assert (select count(*)=before_students from public.students),'no deja ficha huérfana al fallar';
 begin
  perform public.save_class_attendance('activity',activity,jsonb_build_array(jsonb_build_object('id',gen_random_uuid(),'status','present')));
  raise exception 'Marcó persona de otra clase';
 exception when raise_exception then if sqlerrm not like '%ya no está%' then raise;end if;end;
 assert not exists(select 1 from public.payments),'no crea cobros';
 raise notice 'OK: cualquier profesor, cuatro modalidades, altas atómicas, reintentos, cupos y registros protegidos';
end $$;
reset role;
update public.profiles set active=false where id='12000000-0000-0000-0000-000000000002';
set local role authenticated;
do $$ begin
 begin perform public.save_class_attendance('personal','42000000-0000-0000-0000-000000000001','[]');raise exception 'Cuenta inactiva autorizada';
 exception when raise_exception then if sqlerrm not like '%acceso activo%' then raise;end if;end;
 if exists(select 1 from public.payments) then raise exception 'Profesor tiene acceso a pagos';end if;
end $$;
rollback;
