-- Solo PostgreSQL aislado. No ejecutar en producción.
begin;
insert into auth.users(id,email,raw_user_meta_data) values
 ('13000000-0000-0000-0000-000000000001','admin-presence@test.invalid','{}'),
 ('13000000-0000-0000-0000-000000000002','teacher-presence@test.invalid','{}');
update public.profiles set role='admin',active=true where id='13000000-0000-0000-0000-000000000001';
update public.profiles set active=true where id='13000000-0000-0000-0000-000000000002';
set local role authenticated;
set local request.jwt.claim.sub='13000000-0000-0000-0000-000000000002';
do $$ begin
 begin
  perform public.save_teacher_presence('13000000-0000-0000-0000-000000000002',current_date,'morning','confirmed');
  raise exception 'Profesor confirmó su propia jornada';
 exception when raise_exception then if sqlerrm not like '%Solo el administrador%' then raise;end if;end;
end $$;
set local request.jwt.claim.sub='13000000-0000-0000-0000-000000000001';
do $$ declare teacher uuid:='13000000-0000-0000-0000-000000000002';rid uuid;repeated uuid;session uuid;day date:=(now() at time zone 'America/Santiago')::date;begin
 rid:=public.save_teacher_presence(teacher,day,'morning','confirmed');
 repeated:=public.save_teacher_presence(teacher,day,'morning','confirmed');
 assert rid=repeated,'reintento sin duplicar';
 assert (select count(*)=1 from public.teacher_presence where teacher_id=teacher),'una confirmación';
 assert (select confirmed_by=auth.uid() from public.teacher_presence where id=rid),'autor de confirmación';
 begin
  perform public.save_teacher_presence(teacher,day,'day','confirmed');
  raise exception 'Solapó día con mañana';
 exception when raise_exception then if sqlerrm not like '%Ya existe%' then raise;end if;end;
 perform public.save_teacher_presence(teacher,day,'morning','void',null,null,'Error de jornada');
 perform public.save_teacher_presence(teacher,day,'day','confirmed');
 perform public.save_teacher_presence(teacher,day-1,'afternoon','absent',null,null,'Avisó ausencia');
 begin
  perform public.save_teacher_presence(teacher,day+1,'day','confirmed');
  raise exception 'Confirmó jornada futura';
 exception when raise_exception then if sqlerrm not like '%futura%' then raise;end if;end;
 select id,session_date into session,day from public.block_sessions where session_date<=(now() at time zone 'America/Santiago')::date order by session_date desc limit 1;
 rid:=public.save_teacher_presence(teacher,day,'class','confirmed','open_box',session);
 repeated:=public.save_teacher_presence(teacher,day,'class','confirmed','open_box',session);
 assert rid=repeated,'clase no duplicada';
 begin
  perform public.save_teacher_presence(teacher,day-1,'class','confirmed','open_box',session);
  raise exception 'Clase de otra fecha aceptada';
 exception when raise_exception then if sqlerrm not like '%no corresponde%' then raise;end if;end;
 assert not exists(select 1 from public.payments),'confirmar no crea pagos';
end $$;
set local request.jwt.claim.sub='13000000-0000-0000-0000-000000000002';
do $$ begin
 assert not exists(select 1 from public.teacher_presence),'solo administrador consulta confirmaciones';
 raise notice 'OK: clases, jornadas, ausencias explícitas, reintentos, correcciones y permisos';
end $$;
rollback;
