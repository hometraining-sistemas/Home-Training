-- Ejecutar completo en SQL Editor con rol postgres. No crea usuarios ni datos de prueba.
begin;
alter table public.service_attendance add column if not exists status text not null default 'present' check(status in ('present','absent'));
drop policy if exists sattend_admin_update on public.service_attendance;
create policy sattend_admin_update on public.service_attendance for update to authenticated using(private.is_admin()) with check(private.is_admin());
-- El primer registro personal puede hacerlo cualquier profesor; corregirlo requiere admin.
drop policy if exists pss_upd on public.personal_session_students;
create policy pss_upd on public.personal_session_students for update to authenticated
 using(private.is_admin() or (private.is_staff() and attended is null))
 with check(private.is_admin() or (private.is_staff() and recorded_by=auth.uid()));
-- Cualquier integrante activo puede registrar otras actividades; las correcciones son del admin.
drop policy if exists activity_attendance_teacher_insert on public.activity_attendance;
create policy activity_attendance_teacher_insert on public.activity_attendance for insert to authenticated
 with check(private.is_staff() and recorded_by=auth.uid() and exists(select 1 from public.activity_enrollments e join public.activity_sessions s on s.id=e.session_id where e.id=enrollment_id and e.status='enrolled' and s.status='scheduled'));

create or replace function private.check_staff_class(p_kind text,p_session uuid) returns void
language plpgsql security definer set search_path='' as $$
begin
 if not private.is_staff() then raise exception 'Tu cuenta no tiene acceso activo'; end if;
 perform pg_catalog.pg_advisory_xact_lock(pg_catalog.hashtextextended(p_kind||':'||p_session::text,0));
 if p_kind='open_box' then
  perform 1 from public.block_sessions where id=p_session and status='scheduled' for update;
 elsif p_kind='personal' then
  perform 1 from public.personal_sessions where id=p_session and status<>'cancelled' for update;
 elsif p_kind='activity' then
  perform 1 from public.activity_sessions where id=p_session and status='scheduled' for update;
 elsif p_kind='service' then
  perform 1 from public.service_sessions where id=p_session for update;
 else raise exception 'Modalidad no válida';end if;
 if not found then raise exception 'La clase no está disponible. Actualiza la agenda';end if;
end $$;
revoke all on function private.check_staff_class(text,uuid) from public,anon,authenticated;

create or replace function public.save_class_attendance(p_kind text,p_session_id uuid,p_marks jsonb) returns int
language plpgsql security definer set search_path='' as $$
declare mark jsonb; ref uuid; state text; old_state text; n int:=0;
begin
 perform private.check_staff_class(p_kind,p_session_id);
 if jsonb_typeof(p_marks) is distinct from 'array' or jsonb_array_length(p_marks)>500 then raise exception 'Lista de asistencia no válida';end if;
 for mark in select value from jsonb_array_elements(p_marks) loop
  ref:=(mark->>'id')::uuid;state:=mark->>'status';old_state:=null;
  if state is null or state not in ('present','absent') then raise exception 'Estado de asistencia no válido';end if;
  if p_kind='open_box' then
   if not exists(select 1 from public.enrollments where block_session_id=p_session_id and student_id=ref and status='enrolled') then raise exception 'El alumno ya no está en la lista';end if;
   select status into old_state from public.attendance where block_session_id=p_session_id and student_id=ref for update;
  elsif p_kind='personal' then
   perform 1 from public.personal_session_students where id=ref and personal_session_id=p_session_id for update;
   if not found then raise exception 'El alumno ya no está en la lista';end if;
   select case when attended is null then null when attended then 'present' else 'absent' end into old_state from public.personal_session_students where id=ref;
  elsif p_kind='activity' then
   if not exists(select 1 from public.activity_enrollments where id=ref and session_id=p_session_id and status='enrolled') then raise exception 'El alumno ya no está en la lista';end if;
   select status into old_state from public.activity_attendance where enrollment_id=ref for update;
  else
   if not exists(select 1 from public.service_participants p join public.service_sessions s on p.service_id=s.service_id where p.id=ref and s.id=p_session_id) then raise exception 'El participante no corresponde a este servicio';end if;
   select status into old_state from public.service_attendance where participant_id=ref and service_session_id=p_session_id for update;
  end if;
  if old_state=state then continue;end if;
  if old_state is not null and not private.is_admin() then raise exception 'Esta asistencia ya fue registrada. Las correcciones las realiza el administrador';end if;
  if p_kind='open_box' then
   insert into public.attendance(block_session_id,student_id,status,recorded_by) values(p_session_id,ref,state,auth.uid())
    on conflict(block_session_id,student_id) do update set status=excluded.status,recorded_by=auth.uid(),recorded_at=now();
  elsif p_kind='personal' then
   update public.personal_session_students set attended=(state='present'),recorded_by=auth.uid(),recorded_at=now() where id=ref;
  elsif p_kind='activity' then
   insert into public.activity_attendance(enrollment_id,status,recorded_by) values(ref,state,auth.uid())
    on conflict(enrollment_id) do update set status=excluded.status,recorded_by=auth.uid(),recorded_at=now();
  else
   insert into public.service_attendance(service_session_id,participant_id,status,recorded_by) values(p_session_id,ref,state,auth.uid())
    on conflict(service_session_id,participant_id) do update set status=excluded.status,recorded_by=auth.uid(),recorded_at=now();
  end if;
  n:=n+1;
 end loop;
 return n;
end $$;

create or replace function public.add_class_walkin(p_kind text,p_session_id uuid,p_student_id uuid default null,
 p_new_student_id uuid default null,p_full_name text default null,p_nickname text default null) returns uuid
language plpgsql security definer set search_path='' as $$
declare student uuid:=p_student_id; ref uuid; service uuid; record public.students%rowtype;
begin
 perform private.check_staff_class(p_kind,p_session_id);
 if student is null then
  if p_new_student_id is null or length(btrim(coalesce(p_full_name,'')))<2 or length(btrim(coalesce(p_nickname,'')))<2 then raise exception 'Completa el nombre y apodo de la persona';end if;
  select * into record from public.students where id=p_new_student_id;
  if found then
   if record.created_by is distinct from auth.uid() or record.full_name<>btrim(p_full_name) or record.nickname<>btrim(p_nickname) then raise exception 'La ficha nueva cambió. Cierra y vuelve a abrir';end if;
  else
   insert into public.students(id,full_name,nickname,incomplete,created_via,created_by)
    values(p_new_student_id,btrim(p_full_name),btrim(p_nickname),true,'teacher',auth.uid());
  end if;
  student:=p_new_student_id;
 end if;
 if not exists(select 1 from public.students where id=student and active) then raise exception 'Selecciona un alumno activo';end if;
 if p_kind='open_box' then
  insert into public.enrollments(block_session_id,student_id,source,created_by) values(p_session_id,student,'teacher',auth.uid())
   on conflict(block_session_id,student_id) do update set status='enrolled',source='teacher' where enrollments.status='cancelled';
  ref:=student;
 elsif p_kind='personal' then
  select id into ref from public.personal_session_students where personal_session_id=p_session_id and student_id=student;
  if ref is null then
   insert into public.personal_session_students(personal_session_id,student_id) values(p_session_id,student) returning id into ref;
  end if;
 elsif p_kind='activity' then
  insert into public.activity_enrollments(session_id,student_id,created_by) values(p_session_id,student,auth.uid())
   on conflict(session_id,student_id) where student_id is not null do update set status='enrolled';
  select id into ref from public.activity_enrollments where session_id=p_session_id and student_id=student;
 else
  select service_id into service from public.service_sessions where id=p_session_id;
  perform pg_catalog.pg_advisory_xact_lock(pg_catalog.hashtextextended(service::text||':'||student::text,4));
  select id into ref from public.service_participants where service_id=service and student_id=student order by active desc,created_at limit 1;
  if ref is null then
   insert into public.service_participants(service_id,student_id) values(service,student) returning id into ref;
  else update public.service_participants set active=true where id=ref;end if;
 end if;
 -- El guardado reconoce reintentos idénticos y protege registros previos de otro estado.
 perform public.save_class_attendance(p_kind,p_session_id,jsonb_build_array(jsonb_build_object('id',ref,'status','present')));
 return ref;
end $$;
revoke all on function public.save_class_attendance(text,uuid,jsonb),public.add_class_walkin(text,uuid,uuid,uuid,text,text) from public,anon;
grant execute on function public.save_class_attendance(text,uuid,jsonb),public.add_class_walkin(text,uuid,uuid,uuid,text,text) to authenticated;
commit;
notify pgrst,'reload schema';
